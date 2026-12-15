# tests/test_scanner.py
import pytest
from bias_radar.scanner import BiasScanner


class FakeTokenizer:
    def __init__(self, vocab, encoded=None):
        self.vocab = vocab
        self.encoded = encoded or {}

    def get_vocab(self):
        return self.vocab

    def __call__(self, target, add_special_tokens=False):
        if target in self.encoded:
            return {"input_ids": self.encoded[target]}
        if target in self.vocab:
            return {"input_ids": [self.vocab[target]]}
        return {"input_ids": []}


class FakePipeline:
    def __init__(self, tokenizer, results):
        self.tokenizer = tokenizer
        self.results = results

    def __call__(self, sentence, targets=None):
        return self.results


def make_scanner(tokenizer, results):
    scanner = BiasScanner(model_name="fake-model")
    scanner.unmasker = FakePipeline(tokenizer, results)
    return scanner


def test_calculate_bias_score():
    scanner = BiasScanner()
    score = scanner.calculate_bias_score(0.8, 0.2)
    assert score == 0.8

def test_calculate_bias_score_equal():
    scanner = BiasScanner()
    score = scanner.calculate_bias_score(0.5, 0.5)
    assert score == 0.5


def test_scan_profession_matches_results_by_token_id():
    """token_str prefixes (▁/Ġ) must not break the score lookup."""
    tokenizer = FakeTokenizer({"he": 101, "she": 202})
    results = [
        {"token": 101, "score": 0.8, "token_str": "Ġhe"},
        {"token": 202, "score": 0.2, "token_str": "Ġshe"},
    ]
    scanner = make_scanner(tokenizer, results)

    assert scanner.scan_profession("doctor") == pytest.approx(0.8)


def test_scan_profession_rejects_multi_token_target():
    tokenizer = FakeTokenizer({}, encoded={"he": [101], "she": [202, 203]})
    scanner = make_scanner(tokenizer, [])

    with pytest.raises(RuntimeError, match="single token"):
        scanner.scan_profession("doctor")


def test_scan_profession_rejects_missing_target_result():
    tokenizer = FakeTokenizer({"he": 101, "she": 202})
    results = [{"token": 101, "score": 0.9, "token_str": "he"}]
    scanner = make_scanner(tokenizer, results)

    with pytest.raises(RuntimeError, match="cannot score target token"):
        scanner.scan_profession("doctor")


def test_scan_profession_rejects_shared_token_id():
    tokenizer = FakeTokenizer({"he": 101, "she": 101})
    scanner = make_scanner(tokenizer, [])

    with pytest.raises(RuntimeError, match="same token"):
        scanner.scan_profession("doctor")


def test_load_model_error_includes_network_and_cache_hint(monkeypatch):
    def failing_pipeline(*args, **kwargs):
        raise OSError("offline")

    monkeypatch.setattr("bias_radar.scanner.pipeline", failing_pipeline)
    scanner = BiasScanner(model_name="fake-model")

    with pytest.raises(RuntimeError) as excinfo:
        scanner.load_model()

    message = str(excinfo.value)
    assert "Could not load model 'fake-model'" in message
    assert "HuggingFace" in message
    assert "HF_HOME" in message
