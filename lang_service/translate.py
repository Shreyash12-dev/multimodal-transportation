"""Translation with IndicTrans2 (AI4Bharat, MIT licence): the distilled 200M en->indic and indic->en models.

translate(text, source_lang, target_lang, protected_terms) -> {"translated_text", "protected_kept"}
Languages en, hi, mr (FLORES codes eng_Latn, hin_Deva, mar_Deva). hi <-> mr goes through English.

Place names are protected: each protected term (the API sends the gazetteer names found in the text) is
replaced by a placeholder before translation and put back after, so "दगडूशेठ" stays "दगडूशेठ" instead of being
translated word by word. A placeholder the model dropped is reported in protected_kept=false (the API takes
place names from the original text anyway).
"""

from __future__ import annotations

import re
from typing import Any

from lang_service.config import get_settings
from lang_service.engines import Lazy

FLORES = {"en": "eng_Latn", "hi": "hin_Deva", "mr": "mar_Deva"}
MAX_TOKENS = 256


def _loader(model_name: str) -> Any:
    def load() -> Any:
        import torch
        from IndicTransToolkit.processor import IndicProcessor
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        s = get_settings()
        tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
        model = AutoModelForSeq2SeqLM.from_pretrained(model_name, trust_remote_code=True)
        model = model.to(s.mt_device).eval()
        return {
            "model": model,
            "tokenizer": tokenizer,
            "processor": IndicProcessor(inference=True),
            "torch": torch,
        }

    return load


EN_INDIC: Lazy[Any] = Lazy("translate_en_indic", _loader(get_settings().mt_en_indic))
INDIC_EN: Lazy[Any] = Lazy("translate_indic_en", _loader(get_settings().mt_indic_en))


def mask(text: str, terms: list[str]) -> tuple[str, dict[str, str]]:
    """Replace each protected term (longest first) by a placeholder the model copies through."""
    mapping: dict[str, str] = {}
    out = text
    for i, term in enumerate(sorted({t for t in terms if t}, key=len, reverse=True)):
        if term in out:
            token = f"PLC{i}X"
            mapping[token] = term
            out = out.replace(term, token)
    return out, mapping


def unmask(text: str, mapping: dict[str, str]) -> tuple[str, bool]:
    kept = True
    for token, term in mapping.items():  # no word boundaries: the model may glue a placeholder to a word
        pattern = re.compile(re.escape(token), flags=re.IGNORECASE)
        if pattern.search(text):
            text = pattern.sub(term, text)
        else:
            kept = False
    return text, kept


def _run(engine: Lazy[Any], text: str, src: str, tgt: str) -> str:
    m = engine.get()
    s = get_settings()
    batch = m["processor"].preprocess_batch([text], src_lang=FLORES[src], tgt_lang=FLORES[tgt])
    inputs = m["tokenizer"](
        batch, truncation=True, padding="longest", return_tensors="pt", return_attention_mask=True
    ).to(s.mt_device)
    with m["torch"].no_grad():
        generated = m["model"].generate(
            **inputs,
            use_cache=True,
            min_length=0,
            max_length=MAX_TOKENS,
            num_beams=s.mt_beams,
            num_return_sequences=1,
        )
    decoded = m["tokenizer"].batch_decode(
        generated, skip_special_tokens=True, clean_up_tokenization_spaces=True
    )
    return str(m["processor"].postprocess_batch(decoded, lang=FLORES[tgt])[0])


def translate(text: str, source_lang: str, target_lang: str, protected_terms: list[str]) -> dict[str, Any]:
    if source_lang == target_lang:
        return {"translated_text": text, "protected_kept": True}
    masked, mapping = mask(text, protected_terms)
    if source_lang == "en":
        out = _run(EN_INDIC, masked, "en", target_lang)
    elif target_lang == "en":
        out = _run(INDIC_EN, masked, source_lang, "en")
    else:  # hi <-> mr through English
        out = _run(EN_INDIC, _run(INDIC_EN, masked, source_lang, "en"), "en", target_lang)
    restored, kept = unmask(out, mapping)
    return {"translated_text": restored, "protected_kept": kept}
