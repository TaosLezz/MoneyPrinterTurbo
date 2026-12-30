"""Voice references and profiles: samples, saving with rights, references typed as audio."""

import io
import json
import wave

import pytest

from app.studio.errors import StudioError
from app.studio.voices import profiles as voice_profiles


class FakeProfiles:
    ENGINES = {"v3:ref-": "VieNeu V3 Turbo", "f5:": "F5 Vietnamese"}
    KEY = "c" * 24

    def __init__(self, root):
        self.root = root

    def normalize(self, data, start, duration):
        if not 3 <= duration <= 12:
            raise ValueError("Cần đoạn mẫu từ 3 đến 12 giây.")
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setparams((1, 2, 24000, 0, "NONE", ""))
            wav.writeframes(bytes(int(duration * 24000) * 2))
        return buffer.getvalue()

    def save(self, audio, name, transcript):
        folder = self.root / self.KEY
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "ref.wav").write_bytes(audio)
        (folder / "profile.json").write_text(json.dumps({"name": name, "text": transcript}), "utf8")
        return self.KEY

    def labels(self):
        out = {}
        for path in self.root.glob("*/profile.json"):
            info = json.loads(path.read_text("utf8"))
            for prefix, engine in self.ENGINES.items():
                out[prefix + path.parent.name] = f"{info['name']} · {engine} · {path.parent.name[:6]}"
        return out

    def profile_id(self, voice):
        for prefix in self.ENGINES:
            if voice.startswith(prefix):
                return voice[len(prefix):]
        return None

    def load(self, voice):
        key = self.profile_id(voice)
        folder = self.root / key
        info = json.loads((folder / "profile.json").read_text("utf8"))
        if not (folder / "ref.wav").is_file():
            raise OSError("missing")
        return folder / "ref.wav", info


@pytest.fixture
def fake(tmp_path, monkeypatch):
    root = tmp_path / "profiles"
    root.mkdir()
    fp = FakeProfiles(root)
    monkeypatch.setenv("MPT_STUDIO_DATA", str(tmp_path / "data"))
    monkeypatch.setattr(voice_profiles, "_profiles", lambda: fp)
    return fp


def test_cut_sample_rejects_range_outside_3_to_12_seconds(fake, tmp_path):
    src = tmp_path / "up.wav"
    src.write_bytes(b"RIFF" + b"0" * 100)
    with pytest.raises(StudioError) as err:
        voice_profiles.cut_sample(src, 0, 20)
    assert err.value.code == "bad_sample_range"


def test_cut_sample_stores_normalised_sample(fake, tmp_path):
    src = tmp_path / "up.wav"
    src.write_bytes(b"RIFF" + b"0" * 100)
    info = voice_profiles.cut_sample(src, 1.0, 8)
    path = voice_profiles.sample_path(info["sample_id"])
    assert path.read_bytes().startswith(b"RIFF") and info["seconds"] == 8


def test_sample_id_must_be_a_hex_id(fake):
    with pytest.raises(StudioError) as err:
        voice_profiles.sample_path("../../etc/passwd")
    assert err.value.status == 404


def test_saved_profile_is_listed_with_no_delete_and_is_a_reference(fake, tmp_path):
    src = tmp_path / "up.wav"
    src.write_bytes(b"RIFF" + b"0" * 100)
    sample = voice_profiles.cut_sample(src, 0, 5)
    key = voice_profiles.save_profile(voice_profiles.sample_path(sample["sample_id"]), "Giọng Hà", "xin chào các bạn")
    assert key == FakeProfiles.KEY
    listed = voice_profiles.list_profiles()
    assert listed[0]["name"] == "Giọng Hà" and listed[0]["can_delete"] is False
    refs = voice_profiles.references()
    assert refs[0]["kind"] == "audio_reference" and refs[0]["can_speak"] is True


def test_reference_without_audio_cannot_speak(fake):
    folder = fake.root / FakeProfiles.KEY
    folder.mkdir()
    (folder / "profile.json").write_text(json.dumps({"name": "Thiếu mẫu", "text": "x y"}), "utf8")
    refs = voice_profiles.references()
    assert refs[0]["can_speak"] is False and refs[0]["reason"]
