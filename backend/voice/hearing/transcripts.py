def normalized(transcript: str) -> str:
    """
    The punctuation of a sentence can change while it is still being said,
    so transcripts are compared on their words only
    """
    words = "".join(
        character.lower()
        for character in transcript
        if character.isalnum() or character.isspace()
    )
    return " ".join(words.split())
