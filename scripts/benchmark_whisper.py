import time
from pathlib import Path
from faster_whisper import WhisperModel

AUDIO = "data/raw_rss/audio/test/episode_503_technical_test.wav"

results = []

for model_size in ["base", "small"]:

    print(f"\n===== MODEL: {model_size.upper()} =====")

    start = time.time()

    model = WhisperModel(
        model_size,
        device="cpu",
        compute_type="int8",
        cpu_threads=4
    )

    load_time = time.time() - start

    start = time.time()

    segments, info = model.transcribe(
        AUDIO,
        beam_size=5,
        vad_filter=True
    )

    transcript = [segment.text.strip() for segment in segments]

    processing_time = time.time() - start

    print("Language:", info.language)
    print("Segments:", len(transcript))
    print("Model load time:", round(load_time, 2))
    print("Processing time:", round(processing_time, 2))

    Path(
        f"data/raw_rss/audio/test/{model_size}_benchmark.txt"
    ).write_text("\n".join(transcript), encoding="utf-8")

    results.append((model_size, load_time, processing_time))

    del model

print("\n===== BENCHMARK RESULTS =====")

for name, load, process in results:
    print(name, "| Load:", round(load, 2), "| Process:", round(process, 2))
