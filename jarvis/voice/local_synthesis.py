"""Run the optional system speech driver outside the API process."""

import sys
from pathlib import Path


def main() -> None:
    import pyttsx3

    text = sys.stdin.buffer.read().decode("utf-8")
    output = Path(sys.argv[1])
    engine = pyttsx3.init()
    engine.save_to_file(text, str(output))
    engine.runAndWait()
    if not output.is_file() or output.stat().st_size <= 44:
        raise RuntimeError("Speech driver produced no audio")


if __name__ == "__main__":
    main()

