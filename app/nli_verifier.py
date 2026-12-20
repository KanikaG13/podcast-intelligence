import math
import os
from typing import Sequence


class NLIVerifier:
    """Verify whether transcript evidence supports a generated claim."""

    LABELS = {
        0: "contradiction",
        1: "entailment",
        2: "neutral",
    }

    def __init__(
        self,
        model_name: str | None = None,
        device: str | None = None,
        entailment_threshold: float | None = None,
        contradiction_threshold: float | None = None,
        min_margin: float | None = None,
        model=None,
    ):
        self.model_name = model_name or os.getenv(
            "NLI_MODEL_NAME",
            "cross-encoder/nli-deberta-v3-small",
        )

        self.device = device or os.getenv("NLI_DEVICE", "cpu")

        self.entailment_threshold = self._threshold(
            entailment_threshold,
            "NLI_ENTAILMENT_THRESHOLD",
            0.70,
        )

        self.contradiction_threshold = self._threshold(
            contradiction_threshold,
            "NLI_CONTRADICTION_THRESHOLD",
            0.99,
        )

        self.min_margin = self._threshold(
            min_margin,
            "NLI_MIN_MARGIN",
            0.15,
        )

        self.model = model

    @staticmethod
    def _threshold(value, env_name, default):
        result = float(
            value if value is not None
            else os.getenv(env_name, str(default))
        )

        if not 0.0 <= result <= 1.0:
            raise ValueError(
                f"{env_name} must be between 0 and 1."
            )

        return result

    def _load_model(self):
        """Load the model only when semantic verification is requested."""

        if self.model is None:
            from sentence_transformers import CrossEncoder

            self.model = CrossEncoder(
                self.model_name,
                device=self.device,
                max_length=512,
            )

        return self.model

    @staticmethod
    def _softmax(logits):
        maximum = max(logits)
        exponentials = [
            math.exp(value - maximum)
            for value in logits
        ]
        total = sum(exponentials)

        return [
            value / total
            for value in exponentials
        ]

    def verify(
        self,
        claim: str,
        evidence: str | Sequence[str],
    ) -> dict:
        """
        Verify one claim against its retrieved transcript evidence.

        Decisions:
        SUPPORTED
        CONTRADICTED
        INSUFFICIENT_EVIDENCE
        """

        if not isinstance(claim, str) or not claim.strip():
            raise ValueError("Claim cannot be empty.")

        if isinstance(evidence, str):
            premise = evidence.strip()
        elif isinstance(evidence, Sequence):
            premise = "\n".join(
                item.strip()
                for item in evidence
                if isinstance(item, str) and item.strip()
            )
        else:
            raise TypeError(
                "Evidence must be a string or a sequence of strings."
            )

        if not premise:
            return {
                "decision": "INSUFFICIENT_EVIDENCE",
                "reason": "No usable transcript evidence was provided.",
                "claim": claim,
                "probabilities": None,
                "raw_logits": None,
                "margin": None,
            }

        model = self._load_model()

        scores = model.predict(
            [(premise, claim)],
            show_progress_bar=False,
            apply_softmax=False,
        )

        try:
            logits = [
                float(value)
                for value in scores[0]
            ]
        except (TypeError, IndexError):
            raise RuntimeError(
                "The NLI model returned an invalid score structure."
            )

        if (
            len(logits) != 3
            or not all(math.isfinite(value) for value in logits)
        ):
            raise RuntimeError(
                "The NLI model must return three finite class logits."
            )

        probabilities = self._softmax(logits)

        ranked = sorted(
            enumerate(probabilities),
            key=lambda item: item[1],
            reverse=True,
        )

        top_index, top_probability = ranked[0]
        second_probability = ranked[1][1]

        margin = top_probability - second_probability
        top_label = self.LABELS[top_index]

        decision = "INSUFFICIENT_EVIDENCE"
        reason = "The evidence does not meet a verification threshold."

        if margin < self.min_margin:
            reason = "The model's top classes are too close."
        elif (
            top_label == "entailment"
            and top_probability >= self.entailment_threshold
        ):
            decision = "SUPPORTED"
            reason = "Transcript evidence supports the claim."
        elif (
            top_label == "contradiction"
            and top_probability >= self.contradiction_threshold
        ):
            decision = "CONTRADICTED"
            reason = "Transcript evidence contradicts the claim."
        elif top_label == "neutral":
            reason = "The evidence does not establish the claim."

        return {
            "decision": decision,
            "reason": reason,
            "claim": claim,
            "top_label": top_label,
            "probabilities": {
                self.LABELS[index]: probabilities[index]
                for index in range(3)
            },
            "raw_logits": {
                self.LABELS[index]: logits[index]
                for index in range(3)
            },
            "margin": margin,
            "thresholds": {
                "entailment": self.entailment_threshold,
                "contradiction": self.contradiction_threshold,
                "minimum_margin": self.min_margin,
            },
            "model": self.model_name,
        }
