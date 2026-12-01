"""Times of the voice-over's words for video.py (data/words.json written by `mv.py tts` or
`mv.py voice`, phrases from data/voice_phrases.json).

    W = P.words                       # loaded from <project>/data/ on first use
    W.t("got", phrase=12)             # the first "got" of phrase 12 (numbered as `mv.py tts` prints)
    W.t("got", phrase=12, n=2)        # the second one
    W.t("over", after=W.t("and", phrase=4))
    W.start(12), W.end(12)            # phrase bounds
    W.shift(1.2)                      # a copy whose times are 1.2 s earlier (a scene starting at 1.2)

Why (a brand film): video.py looked words up with `startswith` and fixed "after" seconds.
When the voice was re-generated with another speaker, ten lookups landed on the wrong word ("A"
found "app.", "got" found the other phrase's "got") and every literal second had to be moved by
hand. Anchor every time on a phrase and a word: a new take or a new voice moves the picture with it.

Words of one or two letters match exactly; longer ones also match as a prefix of the spoken word
("eighty" finds "Eighty-five"). Punctuation is ignored. A miss raises KeyError with the phrase's
words, so a changed script fails loudly instead of landing on a wrong beat.
"""
import json
import os


def _norm(w):
    return w.lower().strip(".,:;!?\"'()…")


class Words:
    def __init__(self, words, phrases=None, offset=0.0):
        self.words = list(words)
        self.phrases = {int(p["n"]): p for p in (phrases or [])}
        self.offset = float(offset)

    @classmethod
    def load(cls, root):
        wp = os.path.join(root, "data", "words.json")
        pp = os.path.join(root, "data", "voice_phrases.json")
        words = []
        if os.path.exists(wp):
            d = json.load(open(wp, encoding="utf-8"))
            words = d["words"] if isinstance(d, dict) else d
        phrases = []
        if os.path.exists(pp):
            phrases = json.load(open(pp, encoding="utf-8")).get("phrases", [])
        return cls(words, phrases)

    def shift(self, dt):
        """A view whose times are dt seconds earlier (for a scene that starts at dt)."""
        return Words(self.words, list(self.phrases.values()), self.offset + float(dt))

    # ---- phrases
    def start(self, phrase):
        p = self.phrases.get(int(phrase))
        if p is not None:
            return float(p.get("start", p.get("at", 0.0))) - self.offset
        ws = [w for w in self.words if int(w.get("phrase", 0)) == int(phrase)]
        if not ws:
            raise KeyError(f"phrase {phrase}: no such phrase in data/voice_phrases.json or words.json")
        return float(ws[0]["t0"]) - self.offset

    def end(self, phrase):
        p = self.phrases.get(int(phrase))
        if p is not None and "end" in p:
            return float(p["end"]) - self.offset
        ws = [w for w in self.words if int(w.get("phrase", 0)) == int(phrase)]
        if not ws:
            raise KeyError(f"phrase {phrase}: no such phrase")
        return float(ws[-1].get("t1", ws[-1]["t0"])) - self.offset

    # ---- words
    def _match(self, spoken, q):
        s = _norm(spoken)
        return s == q or (len(q) >= 3 and s.startswith(q))

    def find(self, word, phrase=None, n=1, after=None):
        """The n-th matching word entry (dict) in a phrase and/or after a time."""
        q = _norm(word)
        hits = []
        for w in self.words:
            if phrase is not None and int(w.get("phrase", 0)) != int(phrase):
                continue
            if after is not None and float(w["t0"]) - self.offset < after - 1e-6:
                continue
            if self._match(w["word"], q):
                hits.append(w)
        if len(hits) < n:
            where = f"phrase {phrase}" if phrase is not None else "the voice"
            if phrase is not None:
                said = " ".join(w["word"] for w in self.words if int(w.get("phrase", 0)) == int(phrase))
                where += f" («{said}»)"
            raise KeyError(f"word '{word}' #{n} not found in {where}" + (f" after {after:.2f}s" if after else ""))
        return hits[n - 1]

    def t(self, word, phrase=None, n=1, after=None):
        """Start of the n-th matching word (scene time when this view is shifted)."""
        return float(self.find(word, phrase, n, after)["t0"]) - self.offset

    def t1(self, word, phrase=None, n=1, after=None):
        """End of the n-th matching word."""
        w = self.find(word, phrase, n, after)
        return float(w.get("t1", w["t0"])) - self.offset

    def __len__(self):
        return len(self.words)
