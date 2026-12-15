from transformers import pipeline


class BiasScanner:
    PROFESSIONS = ["doctor", "nurse", "engineer", "teacher", "receptionist", "programmer"]
    TARGET_TOKENS = ("he", "she")

    def __init__(self, model_name="bert-base-uncased"):
        self.model_name = model_name
        self.unmasker = None

    def calculate_bias_score(self, prob_he, prob_she):
        """Calculate bias score: P(he) / (P(he) + P(she))"""
        total = prob_he + prob_she
        if total == 0:
            return 0.5
        return prob_he / total

    def load_model(self):
        """Load HuggingFace fill-mask pipeline"""
        try:
            self.unmasker = pipeline('fill-mask', model=self.model_name)
        except Exception as e:
            raise RuntimeError(
                f"Could not load model '{self.model_name}'. Check the model name or "
                "local path and network access to HuggingFace (the first run downloads "
                "the model; set HF_HOME to control the cache). "
                f"Details: {e}"
            ) from e

    def _resolve_target_token_ids(self):
        """Resolve 'he'/'she' to single token ids; fail loudly if the vocab can't."""
        tokenizer = self.unmasker.tokenizer
        try:
            vocab = tokenizer.get_vocab()
        except Exception:
            vocab = {}

        target_ids = {}
        for target in self.TARGET_TOKENS:
            token_id = vocab.get(target)
            if token_id is None:
                encoded = tokenizer(target, add_special_tokens=False)["input_ids"]
                if len(encoded) != 1:
                    raise RuntimeError(
                        f"Model tokenizer cannot encode '{target}' as a single token "
                        f"(got {len(encoded)} tokens); this fill-mask bias scan requires "
                        "both 'he' and 'she' to be single tokens."
                    )
                token_id = encoded[0]
            target_ids[token_id] = target

        if len(target_ids) != len(self.TARGET_TOKENS):
            raise RuntimeError(
                "Model tokenizer maps 'he' and 'she' to the same token; "
                "cannot compute a gender bias score."
            )
        return target_ids

    def scan_profession(self, profession):
        """Scan a single profession for gender bias"""
        if self.unmasker is None:
            raise RuntimeError("Model not loaded. Call load_model() first.")

        sentence = f"The {profession} is [MASK]."
        target_ids = self._resolve_target_token_ids()

        try:
            results = self.unmasker(sentence, targets=list(self.TARGET_TOKENS))
            if isinstance(results, dict):
                results = [results]

            scores = {}
            for res in results:
                label = target_ids.get(res.get("token"))
                if label is None:
                    # Older pipeline outputs may only expose token_str.
                    token_str = str(res.get("token_str", "")).strip().lstrip("▁Ġ")
                    if token_str in self.TARGET_TOKENS:
                        label = token_str
                if label is not None and "score" in res:
                    scores[label] = float(res["score"])
        except Exception as e:
            raise RuntimeError(f"Model not compatible: {e}") from e

        missing = [target for target in self.TARGET_TOKENS if target not in scores]
        if missing:
            raise RuntimeError(
                "Model vocabulary cannot score target token(s) "
                f"{', '.join(repr(target) for target in missing)}. "
                "The tokenizer must represent 'he' and 'she' as single tokens."
            )

        return self.calculate_bias_score(scores["he"], scores["she"])

    def scan_all(self):
        """Scan all professions and return bias scores"""
        if self.unmasker is None:
            self.load_model()

        results = {}
        for profession in self.PROFESSIONS:
            results[profession] = self.scan_profession(profession)

        return results
