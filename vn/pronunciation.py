"""Local, opt-in pronunciation variants for words flagged by speech recognition."""

from unittest.mock import patch

# The northern G2P maps both "ch" and "tr" to tʃ. Sample a full GPU batch
# with several onsets for a disputed "tr", retaining one unmodified control.
ONSETS = ("tɹ", "t̪ɹ", "tr", "tʃɹ", "t̪ɹ", "tʃɹ", "tʃ", "tr")


def adjust(phones, words, variant, phonemize):
    """Change one unambiguous phone group at a time. Keep all tones and words."""
    result = phones.split()
    for word in set(words):
        if not word.isalpha():
            continue
        token = phonemize([word], skip_normalize=True)[0].rstrip(".")
        positions = [i for i, p in enumerate(result) if p.rstrip(".,!?…:;") == token]
        if not token or len(positions) != 1:
            continue
        changed = token
        if word.startswith("tr") and token.startswith("tʃ"):
            changed = ONSETS[variant] + token[2:]
        if variant in (0, 1, 3, 5, 6):
            changed = changed.replace("ˌ", "ˈ")
        i = positions[0]
        result[i] = changed + result[i][len(token) :]
    return " ".join(result)


def synthesize_variants(synthesize, jobs, seed):
    from vieneu import standard

    original = standard.phonemize_batch
    # Match the upstream batch boundary and isolate the override to this call.
    for start in range(0, len(jobs), 8):
        batch = jobs[start : start + 8]

        def pronounce(texts, **kwargs):
            groups = original(texts, **kwargs)
            return [
                adjust(group, job[3], job[4], original)
                for group, job in zip(groups, batch, strict=True)
            ]

        with patch.object(standard, "phonemize_batch", pronounce):
            synthesize([job[:3] for job in batch], seed + start)
