"""Verb/morphology mixin for RUSIT translator."""

from __future__ import annotations

import re
from typing import Optional

class VerbsMixin:
    def _process_imperative(
        self,
        token: str,
        tokens: list[str] | None = None,
        index: int | None = None,
    ) -> Optional[List[str]]:
        parses = self.morph.parse(token)

        impr_parses = [
            p for p in parses if "impr" in str(p.tag)
        ]
        if not impr_parses:
            return None

        parse = max(impr_parses, key=lambda p: p.score)

        # Инфинитив на «ть/ться» не бывает императивом. pymorphy иногда
        # даёт ему низкооценочный разбор редкого глагола в повелительном
        # наклонении («сгруппироваться» → «сгруппироватиться»), из-за
        # чего lexical form удваивала «ся». Такой разбор игнорируем.
        if token.endswith(("ть", "ться")) and any(
            p.tag.POS == "INFN" for p in parses
        ):
            return None

        # Омонимия «попали» = прош.вр. «попасть» / имп. «попалить»:
        # если императивный разбор — неизвестный глагол, а рядом
        # разбор с известной леммой не хуже по score, императиву
        # не бывать — слово пойдёт по обычной глагольной ветке.
        if parse.normal_form not in self.verbs:
            rivals = [
                p
                for p in parses
                if p.tag.POS in {"VERB", "INFN"}
                and p.normal_form in self.verbs
                and p.score >= parse.score
            ]
            if rivals:
                return None

            # «день» — существительное, а не императив редкого «деть»:
            # именной разбор с заметно большей массой перевешивает
            # случайный императивный разбор неизвестного глагола.
            nominal_rivals = [
                p
                for p in parses
                if "impr" not in str(p.tag)
                and p.tag.POS in {"NOUN", "ADJF", "ADJS", "PRON", "NPRO"}
                and p.score > parse.score
            ]
            if nominal_rivals:
                return None

        lemma = parse.normal_form
        reflexive = lemma.endswith(("ся", "сь"))
        lexeme = self._imperative_from_lexeme(
            self._verb_lexeme(lemma)
        )
        tag_str = str(parse.tag)

        result = [lexeme]
        if reflexive:
            result.append(self._particle("reflexive", "ся"))
        if "plur" in tag_str and not self._explicit_you(tokens, index):
            result.insert(0, self._particle("imperative_you", "вы"))
        return result


    def _explicit_you(
        self,
        tokens: list[str] | None,
        index: int | None,
    ) -> bool:
        """Подлежащее «вы» уже стоит перед императивом (§8.1).

        Пропускаем отрицание/частицы: «вы не читайте» — тоже с
        явным подлежащим. Запятая открывает новую клаузу."""
        if tokens is None or index is None:
            return False
        for j in range(index - 1, -1, -1):
            tok = tokens[j]
            if self._is_punctuation(tok):
                return False
            if tok in {"не", "уже", "ещё", "еще", "да", "же", "ли", "бы"}:
                continue
            return tok == "вы"
        return False


    def _imperative_from_lexeme(self, lexeme: str) -> str:
        """Каноническая лексема уже является формой императива (§8)."""
        return lexeme

    # ═══════════════════════════════════════════
    # ГЛАГОЛ / ПРЕДИКАТОР
    # ═══════════════════════════════════════════


    def _process_verb(
        self,
        token: str,
        tokens: list[str],
        index: int,
    ) -> Optional[tuple[list[str], bool]]:

        parses = self.morph.parse(token)
        candidates = [
            p
            for p in parses
            if p.tag.POS in {
                "VERB", "INFN", "PRTF", "PRTS", "ADJS",
            }
        ]
        if not candidates:
            return None

        # Предпочитаем глагольный разбор известного глагола:
        # у форм типа «читаем» pymorphy ставит на первое место
        # краткое причастие («читаемый»), что даёт ложный пассив.
        parse = next(
            (
                p
                for p in candidates
                if p.tag.POS in {"VERB", "INFN"}
                and p.normal_form in self.verbs
            ),
            candidates[0],
        )

        lemma = parse.normal_form.replace("ё", "е")
        if lemma not in self.verbs:
            spacy_lemma = self._spacy_lemma(index)
            if spacy_lemma in self.verbs:
                lemma = spacy_lemma

        if lemma == "быть":
            return None

        # ── Краткое причастие / прилагательное = пассив ──
        if parse.tag.POS in {"PRTF", "PRTS", "ADJS"}:
            # Защита: неизвестное слово с морфологическим разбором
            # «краткое прилагательное» (напр. «зоркало») — не пассив,
            # а неизвестное слово; оно пройдёт в вывод как есть.
            verb_lemma = self._participle_to_verb(parse.normal_form)
            if verb_lemma not in self.verbs:
                return None
            return self._process_participle(
                parse, token, tokens, index
            )

        # ── Мутатив ──
        # «становиться» тоже мутатив, а не возвратный глагол.
        if lemma in {"стать", "становиться"}:
            result = self._tense_and_aspect(parse, lemma)
            result.append(self._particle("mutative_state", "ста"))
            return result, False

        # ── Возвратный глагол ──
        if lemma.endswith(("ся", "сь")):
            base = re.sub(r"(ся|сь)$", "", lemma)
            lexeme = self._verb_lexeme(base)
            result = self._tense_and_aspect(parse, base)
            result.append(lexeme)
            result.append(self._particle("reflexive", "ся"))
            return result, False

        # ── Результативный глагол ──
        if lemma in self.aspect_verbs:
            result = self._tense_only(parse)
            result.extend(self.aspect_verbs[lemma].split())
            return result, False

        # ── Фаза (БЕЗ маркера времени) ──
        if lemma in {"начать", "начинать"}:
            return [self._particle("inchoative", "нач")], False

        if lemma in {"перестать", "переставать"}:
            return [self._particle("cessative", "пере")], False

        if lemma in {"продолжить", "продолжать"}:
            return [self._particle("continuative", "прод")], False

        # ── Обычный глагол ──
        # Неизвестная лемма допускается, только если словоформа
        # уверенно глагольная (суммарная масса глагольных разборов);
        # тогда лексема выводится от основы («закрыть» → «закры»).
        # Иначе («русит» как имя: масса существительных выше)
        # слово пройдёт дальше и сохранится как есть.
        if lemma not in self.verbs:
            verb_mass = sum(
                p.score
                for p in parses
                if p.tag.POS
                in {"VERB", "INFN", "PRTF", "PRTS"}
            )
            if verb_mass < 0.5:
                return None

        lexeme = self._verb_lexeme(lemma)
        result = self._tense_and_aspect(parse, lemma)
        result.append(lexeme)
        return result, False

    # ═══════════════════════════════════════════
    # ПРИЧАСТИЕ = ПАССИВ
    # ═══════════════════════════════════════════


    def _process_participle(
        self, parse, token, tokens, index,
    ) -> tuple[list[str], bool]:
        result: list[str] = []

        # Граничная частица: завершённость. Завершённый пассив —
        # кон; действительное причастие несовершенного вида
        # («человек, который сиди») — без частицы.
        aspect = parse.tag.aspect
        tag_str = str(parse.tag)
        passive = "pssv" in tag_str
        past = "past" in tag_str
        if aspect == "perf" or (passive and past):
            result.append(self._particle("telic", "кон"))

        verb_lemma = self._participle_to_verb(parse.normal_form)
        result.append(self._verb_lexeme(verb_lemma))

        return result, True


    def _participle_to_verb(self, participle_lemma: str) -> str:
        for p in self.morph.parse(participle_lemma):
            if p.tag.POS == "INFN":
                return p.normal_form

        # Раньше здесь было совпадение первых трёх букв с лексемой
        # глагола: «красивый» превращалось в «красть» → «крад».
        # Надёжные источники — инфинитив из разбора и суффикс
        # причастия; короткий префикс даёт слишком много ложных пар.
        for suffix in ("нный", "енный", "тый", "атый", "ялый"):
            if participle_lemma.endswith(suffix):
                stem = participle_lemma[: -len(suffix)]
                candidate = stem + "ть"
                if candidate in self.verbs:
                    return candidate
                return candidate

        return participle_lemma


    def _is_passive_participle(self, token: str) -> bool:
        for p in self.morph.parse(token):
            if p.tag.POS in {"PRTF", "PRTS", "ADJS"}:
                return True
        return False

    # ═══════════════════════════════════════════
    # МУТАТИВ
    # ═══════════════════════════════════════════


    def _get_tense(self, parse) -> Optional[str]:
        tense = parse.tag.tense
        if tense in ("past", "futr", "pres"):
            return tense
        tag_str = str(parse.tag)
        if "past" in tag_str:
            return "past"
        if "futr" in tag_str:
            return "futr"
        return None


    def _dedupe_tam(
        self, result: list[str], emitted: set[str]
    ) -> list[str]:
        """Не повторять показатели времени/границы в одном предложении.

        Валидатор допускает не более одной граничной частицы на фразу,
        поэтому второй и последующие глаголы сохраняют только лексему
        (и, если нужно, ещё не встречавшуюся граничную частицу).
        """
        repeatable = {
            "был", "буд",
            "кон", "нач", "пере", "прод", "получ", "перест",
        }
        out: list[str] = []
        for part in result:
            if part in repeatable:
                if part in emitted:
                    continue
                emitted.add(part)
            out.append(part)
        return out

    def _tense_only(self, parse) -> list[str]:
        result: list[str] = []
        tense = self._get_tense(parse)
        if tense == "past":
            result.append(self._particle("past", "был"))
        elif tense == "futr":
            result.append(self._particle("future", "буд"))
        return result


    def _tense_and_aspect(self, parse, lemma: str) -> list[str]:
        result: list[str] = []

        if parse.tag.POS == "INFN":
            return result

        tense = self._get_tense(parse)
        aspect = parse.tag.aspect

        # Прошедшее совершенное вида выражается одной граничной
        # частицей «кон»: отдельный показатель «был» не нужен
        # (ср. «я кон купи книга»). Несовершенное прошедшее
        # по-прежнему маркируется «был».
        if tense == "past":
            if aspect != "perf":
                result.append(self._particle("past", "был"))
        elif tense == "futr":
            result.append(self._particle("future", "буд"))

        if aspect == "perf" and parse.tag.POS != "INFN":
            result.append(self._particle("telic", "кон"))

        return result

    # ═══════════════════════════════════════════
    # LEXICON ACCESS
    # ═══════════════════════════════════════════


    def _verb_lexeme(self, lemma: str) -> str:
        if lemma in self.verbs:
            return self.verbs[lemma]

        if lemma.endswith(("ся", "сь")):
            base = re.sub(r"(ся|сь)$", "", lemma)
            if base in self.verbs:
                return self.verbs[base]
            # «сгруппироваться» → «сгруппировать»: основа уже содержит
            # инфинитивное «ть», прибавлять ещё одно нельзя.
            candidates = (
                [base, base + "ть"]
                if base.endswith("ть")
                else [base + "ть", base]
            )
            for candidate in candidates:
                if candidate in self.verbs:
                    return self.verbs[candidate]
            if base.endswith("ть"):
                return self._derive_verb_lexeme(base)

        return self._derive_verb_lexeme(lemma)


    def _derive_verb_lexeme(self, lemma: str) -> str:
        if lemma.endswith("чь"):
            lexeme = lemma[:-2] + "г"
        elif lemma.endswith("сть"):
            lexeme = lemma[:-3] + "д"
        elif lemma.endswith("ти"):
            lexeme = lemma[:-2] + "и"
        elif lemma.endswith("ть"):
            stem = lemma[:-2]
            lexeme = stem + "ти" if self._requires_epenthesis(stem) else stem
        else:
            lexeme = lemma
        return self._normalize_verb_lexeme(lexeme)


    def _normalize_verb_lexeme(self, lexeme: str) -> str:
        """Правило 7: лексемы длиннее трёх букв оканчиваются на `и`."""
        if len(lexeme) <= 3:
            return lexeme
        if lexeme[-1] in "аеёиоуыэюя":
            return lexeme[:-1] + "и"
        if lexeme[-1] in "бвгджзйклмнпрстфхцчшщ":
            return lexeme + "и"
        return lexeme


    def _requires_epenthesis(self, stem: str) -> bool:
        if stem in {"би", "мы", "вы", "да", "не", "ли", "бы"}:
            return True
        return bool(
            re.fullmatch(
                r"[бвгджзйклмнпрстфхцчшщ][аеёиоуыэюя]", stem
            )
        )

    # ═══════════════════════════════════════════
    # NOMINAL
    # ═══════════════════════════════════════════


    def _instrumental_np_started(
        self, tokens: list[str], index: int
    ) -> bool:
        """Маркер «с» уже открыл эту именную группу.

        Маркер ставится один раз на NP (§13): «с красный ручка», а не
        «красный с ручка». У прилагательного творительный разбор может
        быть маловероятным («красной» — 0.12), поэтому сохраняем
        группу и после прилагательного."""
        for j in range(index - 1, -1, -1):
            prev = tokens[j]
            if self._is_punctuation(prev):
                return False
            if prev in self.prepositions or prev in self.conjunctions:
                return False
            if self._is_instrumental(prev):
                return True
            return self._is_adjectival(prev)
        return False


    def _is_gerund(self, token: str) -> bool:
        """Деепричастие: застывшая форма сохраняется как есть (§15.4)."""
        return any(
            p.tag.POS == "GRND"
            for p in self.morph.parse(token)
        )


    def _is_adjectival(self, token: str) -> bool:
        return any(
            p.tag.POS in {"ADJF", "PRTF"}
            for p in self.morph.parse(token)
        )


    def _is_instrumental_modifier(
        self, token: str, tokens: list[str], index: int
    ) -> bool:
        """Прилагательное при творительном существительном.

        pymorphy нередко даёт творительному прилагательному низкую
        вероятность («красной ручкой»), поэтому группу распознаём по
        существительному справа."""
        if not self._is_adjectival(token):
            return False
        next_tok = self._next_meaningful_token(tokens, index)
        return next_tok is not None and self._is_instrumental(next_tok)


    def _is_instrumental(self, token: str) -> bool:
        for parse in self.morph.parse(token):
            if (
                parse.tag.POS in {
                    "NOUN", "ADJF", "PRTF", "NPRO",
                }
                and "ablt" in str(parse.tag)
                and parse.score > 0.5
            ):
                return True
        return False


    def _is_animate_instrumental(self, token: str) -> bool:
        """Одушевлённое существительное в творительном —
        кандидат в агенты пассива. Неодушевлённое («артефактами»)
        — главное слово причастия, а не агент."""
        personal = {"я", "ты", "он", "она", "мы", "вы", "они", "себя"}
        for parse in self.morph.parse(token):
            tag = str(parse.tag)
            if (
                parse.tag.POS == "NOUN"
                and "ablt" in tag
                and "anim" in tag
            ):
                return True
            if parse.tag.POS in {"NPRO", "PRON"} and "ablt" in tag:
                if parse.normal_form.replace("ё", "е") in personal:
                    return True
        return False

    # ═══════════════════════════════════════════
    # HELPERS
    # ═══════════════════════════════════════════

