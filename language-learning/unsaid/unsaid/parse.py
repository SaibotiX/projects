"""Turns raw text into parsed sentences with UDPipe."""

from pathlib import Path

from ufal.udpipe import Model, ProcessingError, Sentence as RawSentence

from .structures import Sentence, Token

MODEL = Path(__file__).resolve().parent.parent / "vendor" / "english-ewt-ud-2.5-191206.udpipe"


class Parser:
    def __init__(self, path=MODEL):
        self.model = Model.load(str(path))
        if self.model is None:
            raise RuntimeError(f"No language model at {path}. Run: python3 setup.py")

    def __call__(self, text):
        """Parsed sentences. A line break always ends a sentence."""
        for line in text.splitlines():
            if not line.strip():
                continue
            tokenizer = self.model.newTokenizer(Model.DEFAULT)
            tokenizer.setText(line)
            error = ProcessingError()
            raw = RawSentence()
            while tokenizer.nextSentence(raw, error):
                self.model.tag(raw, Model.DEFAULT)
                self.model.parse(raw, Model.DEFAULT)
                yield Sentence(raw.getText(), [
                    Token(w.id, w.form, w.lemma, w.upostag, w.xpostag,
                          dict(f.split("=", 1) for f in w.feats.split("|") if "=" in f),
                          w.head, w.deprel)
                    for w in list(raw.words)[1:]])
                raw = RawSentence()
            if error.occurred():
                raise RuntimeError(error.message)
