import time
from pathlib import Path
from faster_whisper import WhisperModel

AUDIO_PATH = Path(
    "data/raw_rss/audio/test/episode_503_test.wav"
)

OUTPUT_PATH = Path(
    "data/raw_rss/audio/test/episode_503_transcript.txt"
)

print("Loading Faster-Whisper model...")

start_time = time.time()

model = WhisperModel(
    "base",
    device="cpu",
    compute_type="int8",
    cpu_threads=4
)

print("Model loaded successfully.")

print("\nStarting transcription...")

segments, info = model.transcribe(
    str(AUDIO_PATH),
    beam_size=5,
    vad_filter=True
)

transcript_lines = []

for segment in segments:
    line = (
        f"[{segment.start:.2f}s - {segment.end:.2f}s] "
        f"{segment.text.strip()}"
    )

    print(line)
    transcript_lines.append(line)

OUTPUT_PATH.write_text(
    "\n".join(transcript_lines),
    encoding="utf-8"
)

elapsed = time.time() - start_time

print("\n===== TRANSCRIPTION SUMMARY =====")
print("Detected language:", info.language)
print("Language probability:", round(info.language_probability, 3))
print("Segments:", len(transcript_lines))
print("Processing time:", round(elapsed, 2), "seconds")
print("Transcript saved:", OUTPUT_PATH)
