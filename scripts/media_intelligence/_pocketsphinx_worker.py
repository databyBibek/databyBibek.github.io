"""Isolated synthetic PocketSphinx worker. Called only by the bounded adapter."""

from importlib.metadata import version
import json
import wave


def main():
    if version("pocketsphinx") != "5.0.4":
        raise ValueError("pocketsphinx_version_mismatch")
    from pocketsphinx import Decoder

    with wave.open("speech.wav", "rb") as audio:
        if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate(), audio.getcomptype()) != (
            1, 2, 16000, "NONE"
        ) or not 1 <= audio.getnframes() <= 16_000 * 20:
            raise ValueError("speech_pcm_required")
        frame_count = audio.getnframes()
        pcm = audio.readframes(frame_count)
        if len(pcm) != frame_count * 2:
            raise ValueError("incomplete_pcm")
    decoder = Decoder(loglevel="ERROR", samprate=16000)
    decoder.start_utt()
    decoder.process_raw(pcm, no_search=False, full_utt=True)
    decoder.end_utt()
    observations = []
    for segment in decoder.seg() or ():
        word = segment.word
        if word.startswith(("<", "[")):
            continue
        # Default decoder frame rate is 100 Hz. End frames are inclusive.
        start = segment.start_frame * 10
        end = min((segment.end_frame + 1) * 10, frame_count * 1000 // 16000)
        if 0 <= start < end:
            observations.append([start, end, word.split("(", 1)[0]])
    print(json.dumps(observations, ensure_ascii=True))


if __name__ == "__main__":
    main()
