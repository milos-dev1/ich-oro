# --- begin LodeCouncil (reachable choice / resilience layer) ---
LODE_CALL_CAP = 40
LODE_SPEND_SOFT = 0.048
LODE_SPEND_HARD = 0.072
LODE_PICK_ROUNDS = 3
LODE_GUARD_ROUNDS = 4
LODE_RESCUE_ROUNDS = 3
LODE_BACKOFF = (0.35, 0.85)


def _lode_tokens(text: str) -> set[str]:
    return {w for w in re.findall('[0-9a-z]{3,}', (text or '').lower()) if w not in {'the', 'and', 'for', 'with', 'from'}}


def _lode_need_parts(need: str) -> tuple[str, str]:
    prop, _, rest = (need or '').partition(':')
    return (prop.strip().lower(), rest.strip().lower())


def _lode_key_words(key: Any) -> list[str]:
    spaced = re.sub('([a-z0-9])([A-Z])', '\\1 \\2', str(key))
    return re.findall('[a-z0-9]+', re.sub('[_\\-]+', ' ', spaced).lower())


class LodeCouncil:
    """Final-pick, no-match guard, lane relay, call/spend governor, empty-cart safety."""

    def _state(self) -> None:
        super()._state()
        self.lode_pick_mark = ''
        self.lode_pick_rounds = 0
        self.lode_guard_rounds = 0
        self.lode_rescue_rounds = 0
        self.lode_guard_broadened: set[int] = set()
        self.lode_probed: set[str] = set()
        self.lode_guard_asked = False
        self.lode_rescue_asked = False
        self.lode_flagged: list[int] = []
        self.lode_soft_seen = False
        self.lode_hard_seen = False
        self.lode_relay_hits = 0
        self.lode_empty_fills = 0
        self.lode_schema_fills = 0

    def lode_stamp(self) -> str:
        needs = tuple(sorted((n, need) for n, need in self.needs_now()))
        cart = tuple(sorted((i, self.held_units(i) or 1) for i in self.cart_ids()))
        return f'{len(self.seen_order)}|{len(self.full)}|{needs}|{cart}|{round(self.cost, 4)}'

    def lode_listing_blob(self, ident: str) -> str:
        row = self.rows.get(ident) or {}
        full = self.full.get(ident) or row
        return _dump(full) if full else _dump(row)

    def _lode_heard(self) -> set[str]:
        return set(re.findall('[a-z0-9]+', (getattr(self, 'request', None) or '').lower()))

    def _lode_stressed(self) -> set[str]:
        """Words the request says more than once: restated needs, not passing chatter."""
        seen: dict[str, int] = {}
        for w in re.findall('[a-z0-9]+', (getattr(self, 'request', None) or '').lower()):
            seen[w] = seen.get(w, 0) + 1
        return {w for w, n in seen.items() if n >= 2}

    def _lode_stem_hit(self, word: str, heard: set[str]) -> bool:
        if not word:
            return False
        if word in heard:
            return True
        if len(word) < 4:
            return False
        if any((c.isdigit() for c in word)):
            return False
        for h in heard:
            if len(h) >= 4 and h.isalpha() and (h.startswith(word) or word.startswith(h)):
                return True
        return False

    def lode_field_clash(self, ident: str) -> bool:
        """Request names a fact key but this listing's value for it is absent from the request."""
        if ident not in self.full:
            return False
        heard = self._lode_heard()
        if not heard:
            return False
        block = dict(_lxfact_block(self.full.get(ident) or {}) or {})
        rows = []
        ok_sigs: set[tuple[str, ...]] = set()
        for key, raw in block.items():
            if not isinstance(raw, str) or not raw.strip():
                continue
            kwords = [w for w in _lode_key_words(key) if len(w) >= 3]
            sig = [w for w in kwords if len(w) >= 4]
            if not sig:
                continue
            hits = sum(1 for w in sig if self._lode_stem_hit(w, heard))
            value = [w for w in re.findall('[a-z0-9]+', raw.lower()) if len(w) >= 3 and w not in {'the', 'and', 'for', 'with', 'from'}]
            mark = tuple(sorted(sig))
            rows.append((mark, hits, value))
            if value and all(self._lode_stem_hit(v, heard) for v in value):
                ok_sigs.add(mark)
        for mark, hits, value in rows:
            if mark in ok_sigs:
                continue
            if hits < max(1, (len(mark) + 1) // 2):
                continue
            if not value:
                continue
            return True
        return False

    def lode_slot_miss(self, ident: str, number: int = 0) -> bool:
        number = number or (self.item_of(ident) if hasattr(self, 'item_of') else 0) or 0
        if ident not in self.full:
            return False
        if self.lode_field_clash(ident):
            return True
        heard = self._lode_heard()
        if not heard:
            return False
        stressed = self._lode_stressed()
        block = dict(_lxfact_block(self.full.get(ident) or {}) or {})
        peers: dict[str, set[str]] = {}
        ids = list(self.item_ids(number)) if number and hasattr(self, 'item_ids') else []
        for oid in ids or list(self.full):
            if oid not in self.full:
                continue
            ob = _lxfact_block(self.full.get(oid) or {}) or {}
            for k, v in ob.items():
                if isinstance(v, str) and v.strip():
                    peers.setdefault(k, set()).add(v.strip().lower())
        for key, raw in block.items():
            if not isinstance(raw, str) or not raw.strip():
                continue
            alts = peers.get(key) or set()
            if len(alts) < 2:
                continue
            mine = raw.strip().lower()
            mine_tok = _lode_tokens(mine)
            linked = any((self._lode_stem_hit(w, heard) for w in _lode_key_words(key) if len(w) >= 4))
            covered = [alt for alt in alts if _lode_tokens(alt) and _lode_tokens(alt) <= heard and (linked or _lode_tokens(alt) <= stressed)]
            if not covered:
                continue
            if mine_tok and mine_tok <= heard:
                continue
            if any(alt != mine for alt in covered):
                return True
        return False

    def proven(self, ident: str, number: int) -> bool:
        if self.lode_slot_miss(ident, number):
            return False
        if not super().proven(ident, number):
            return False
        needs = [need for n, need in self.needs_now() if n == number and not (self.wish_only_need(n, need) if hasattr(self, 'wish_only_need') else False)]
        if needs:
            return True
        return ident in self.full

    def unfit(self, ident: str, number: int = 0) -> bool:
        if super().unfit(ident, number):
            return True
        number = number or (self.item_of(ident) if hasattr(self, 'item_of') else 0) or 0
        return bool(number) and self.lode_slot_miss(ident, number)

    def lode_silence_ok(self, ident: str, need: str) -> bool | None:
        """Three-way: True met, False contradicted, None unverified (silence).

        Never treat fuzzy title/token overlap as proof — that buys attr distractors.
        """
        ok, why = self.key_verdict(ident, need)
        if ok is True:
            return True
        if ok is False:
            return False
        return None

    def lode_pool_gaps(self, ident: str, number: int) -> tuple[list[str], list[str]]:
        failed: list[str] = []
        open_needs: list[str] = []
        for n, need in self.needs_now():
            if n != number:
                continue
            pointed = self.ref_need(need) if hasattr(self, 'ref_need') else need
            if pointed == '':
                failed.append(need)
                continue
            use = pointed or need
            if self.said_only(n, need) if hasattr(self, 'said_only') else False:
                continue
            verdict = self.lode_silence_ok(ident, use)
            if verdict is False:
                failed.append(need)
            elif verdict is None:
                open_needs.append(need)
        return (failed, open_needs)

    def lode_eligible(self, ident: str, number: int) -> bool:
        if ident not in self.rows:
            return False
        if self.sold_out(ident) or not self.buyable(ident):
            return False
        if not self.price_fits(ident, number):
            return False
        failed, _ = self.lode_pool_gaps(ident, number)
        return not failed

    def lode_pool(self, number: int) -> list[str]:
        ids = list(self.item_ids(number)) if hasattr(self, 'item_ids') else list(self.seen_order)
        out = [i for i in ids if self.lode_eligible(i, number)]
        # Prefer opened / proven first, then cheaper.
        def key(ident: str) -> tuple:
            failed, open_needs = self.lode_pool_gaps(ident, number)
            proven = 0 if (not open_needs and not failed and ident in self.full) else 1
            price = self.price_of(ident)
            return (proven, len(open_needs), price if price is not None else 1e18, ident)
        return sorted(out, key=key)

    def lode_measure(self, ident: str, measure: str) -> float | None:
        if not measure:
            return None
        row = self.full.get(ident) or self.rows.get(ident) or {}
        want = _lode_tokens(measure)
        best = None
        for key, value in row.items():
            if not isinstance(value, (int, float, str)):
                continue
            if want and not (_lode_tokens(str(key)) & want):
                continue
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                best = float(value)
                break
            if isinstance(value, str):
                found = re.search(r'(-?\d+(?:\.\d+)?)', value.replace(',', ''))
                if found:
                    best = float(found.group(1))
                    break
        return best

    def lode_rank(self, ids: list[str], number: int) -> list[str]:
        pick = str((self.brief or {}).get('pick') or 'any')
        measure = str((self.brief or {}).get('pick_measure') or '')
        if pick == 'cheapest' or pick not in ('most', 'least'):
            return sorted(ids, key=lambda i: (self.price_of(i) if self.price_of(i) is not None else 1e18, i))
        scored = []
        for ident in ids:
            val = self.lode_measure(ident, measure)
            if val is None:
                continue
            scored.append((val, ident))
        if not scored:
            return sorted(ids, key=lambda i: (self.price_of(i) if self.price_of(i) is not None else 1e18, i))
        scored.sort(key=lambda p: p[0], reverse=(pick == 'most'))
        return [i for _, i in scored] + [i for i in ids if i not in {x for _, x in scored}]

    def lode_verify_open(self, ident: str, number: int, keep: int) -> None:
        failed, open_needs = self.lode_pool_gaps(ident, number)
        if failed or not open_needs or ident in self.full:
            return
        if self.left() <= keep + 1:
            return
        try:
            self.fill_facts([ident], keep)
        except Exception as err:
            self.trace.append({'kind': 'lode_open_fail', 'id': ident, 'error': str(err)[:120]})

    def lode_live_needs(self, number: int) -> list[str]:
        return [need for n, need in self.needs_now() if n == number and not self.wish_only_need(n, need)]

    def lode_variant_phrase(self, ident: str) -> str:
        """Headline of a listing without bracketed codes or its own fact values: variants of one product share it."""
        title = self.title_key()
        head = str((self.rows.get(ident) or {}).get(title) or '') if title else ''
        own: set[str] = set()
        for raw in (_lxfact_block(self.full.get(ident) or {}) or {}).values():
            if isinstance(raw, str):
                own.update(re.findall('[0-9a-z]+', raw.lower()))
        kept = [w for w in re.sub(r'\[[^\]]*\]', ' ', head).split() if w.strip('()&:,;').lower() not in own]
        return ' '.join(kept[:14]) if len(kept) >= 2 else ''

    def lode_probe_siblings(self, ident: str, number: int, keep: int) -> list[str]:
        """Silent briefs prove nothing from needs, so look for sibling variants before trusting a pick."""
        if ident in self.lode_probed or self.lode_live_needs(number):
            return []
        self.lode_probed.add(ident)
        phrase = self.lode_variant_phrase(ident)
        if not phrase or phrase in self.lode_probed or self.left() <= keep + 5:
            return []
        self.lode_probed.add(phrase)
        fresh = self.lode_widen_once(number, phrase)
        self.trace.append({'kind': 'lode_siblings', 'id': ident, 'fresh': fresh[:6]})
        return fresh

    def lode_choose(self, number: int, keep: int) -> dict[str, Any]:
        pool = self.lode_pool(number)
        line = next((i for i in self.cart_ids() if self.item_of(i) == number), None)
        for ident in list(pool)[:6]:
            self.lode_verify_open(ident, number, keep)
        pool = self.lode_pool(number)
        ranked = self.lode_rank(pool, number)
        winner = None
        for ident in ranked:
            failed, open_needs = self.lode_pool_gaps(ident, number)
            if failed:
                continue
            if open_needs and ident not in self.full:
                continue
            if open_needs:
                # Still open after detail: treat as not yet verified enough to buy.
                continue
            winner = ident
            break
        if winner and self.lode_probe_siblings(winner, number, keep):
            return self.lode_choose(number, keep)
        line_bad = False
        line_verdict = None
        if line:
            failed, open_needs = self.lode_pool_gaps(line, number)
            line_bad = bool(failed)
            line_verdict = False if failed else (True if not open_needs else None)
        return {
            'winner': winner,
            'line': line,
            'line_bad': line_bad,
            'line_verdict': line_verdict,
            'pool': ranked[:8],
        }

    def lode_apply_swaps(self, swaps: dict[str, tuple[str | None, int, str]], keep: int, head: str) -> str:
        cart = self.roles.get('cart')
        if not swaps or not cart:
            return ''
        gone = [old for old, _, _ in swaps.values() if old]
        lines = {i: self.held_units(i) or 1 for i in self.cart_ids() if i not in gone}
        for new, (_, number, _) in swaps.items():
            lines[new] = self.items[number - 1].qty
        calls = self.cart_calls(lines, gone) if hasattr(self, 'cart_calls') else None
        if not calls or len(calls) + keep > self.left():
            self.trace.append({'kind': 'lode_pick', 'step': 'swap_skipped', 'lines': lines})
            return ''
        for args in calls:
            faults: list[str] = []
            shaped = _shape(args, self.schemas.get(cart), 'args', faults)
            reply = None if faults else self.act(cart, shaped)
            if reply is None or self.finished:
                return ''
            self.note_cart(cart, shaped)
            self.observe(cart, reply.get('observation'))
        moved = '; '.join(f"{old or 'none'}->{new} ({why})" for new, (old, _, why) in swaps.items())
        self.trace.append({'kind': 'lode_pick', 'step': 'swapped', 'swaps': sorted(swaps)})
        return f'{head}: {moved}. Cart now: {self.cart_text()}.'

    def final_verify_pass(self, forced: bool = False) -> str:
        stamp = self.lode_stamp()
        if self.finished or self.lode_pick_rounds >= LODE_PICK_ROUNDS or stamp == self.lode_pick_mark:
            return ''
        if not self.roles.get('cart') or self.left() <= self.tail() + 1 or self.broke:
            return ''
        self.lode_pick_mark = stamp
        self.lode_pick_rounds += 1
        keep = self.tail() + 1 + len(self.items)
        swaps: dict[str, tuple[str | None, int, str]] = {}
        self.lode_flagged = []
        report: dict[int, Any] = {}
        for number in range(1, len(self.items) + 1):
            got = self.lode_choose(number, keep)
            report[number] = {k: got[k] for k in ('winner', 'line', 'line_bad', 'line_verdict')}
            winner, line = got['winner'], got['line']
            if winner and winner != line and (line is None or got['line_bad']):
                why = 'contradicts a stated need' if got['line_bad'] else 'ranks ahead under the pick rule with every need verified'
                swaps[winner] = (line, number, why)
            elif not winner and got['line_bad'] and got['line_verdict'] is False:
                self.lode_flagged.append(number)
        self.trace.append({'kind': 'lode_pick', 'forced': forced, 'report': report, 'flagged': self.lode_flagged})
        if not swaps:
            return ''
        return self.lode_apply_swaps(swaps, keep, "Lodestar final verify pass updated the cart")

    def lode_gap_items(self) -> list[int]:
        out = []
        for number in range(1, len(self.items) + 1):
            pool = self.lode_pool(number)
            if not pool:
                out.append(number)
                continue
            if all(self.lode_pool_gaps(i, number)[0] for i in pool):
                out.append(number)
        return out

    def lode_widen_once(self, number: int, phrase: str = '') -> list[str]:
        plan = self.value_template()
        item = self.items[number - 1]
        if not phrase:
            phrase = (item.name or item.shelf or '').strip()
            # Core product phrase only (drop long attribute tails).
            phrase = ' '.join(phrase.split()[:4])
        if not plan or not phrase or self.left() <= self.tail() + 3:
            return []
        tool, base, field = plan
        faults: list[str] = []
        args = _shape({**base, field: phrase}, self.schemas.get(tool), 'args', faults)
        before = set(self.rows)
        reply = None if faults else self.act(tool, args)
        if reply is None or self.finished:
            return []
        self.observe(tool, reply.get('observation'))
        fresh = [i for i in self.seen_order if i not in before]
        if fresh:
            try:
                self.fill_facts(fresh[:4], self.tail() + 2)
            except Exception:
                pass
        self.trace.append({'kind': 'lode_widen', 'item': number, 'fresh': fresh[:8], 'query': phrase[:80]})
        return fresh

    def lode_ask_gap(self, number: int) -> str:
        if self.lode_guard_asked or not self.roles.get('ask'):
            return ''
        if self.msgs_free() <= 1:  # keep one message in reserve
            return ''
        item = self.items[number - 1]
        # Prefer an open attribute from unverified candidates, never brand/seller.
        label = None
        samples: list[str] = []
        for ident in self.item_ids(number)[:8]:
            _, open_needs = self.lode_pool_gaps(ident, number)
            for need in open_needs:
                prop, _ = _lode_need_parts(need)
                if prop and prop not in {'brand', 'seller', 'shop', 'store', 'vendor', 'maker'}:
                    label = prop
                    break
            if label:
                break
        if not label:
            return ''
        self.lode_guard_asked = True
        text = f'For the {item.name}, which {label} should I require?'
        try:
            batch = [(number, label, text)]
            self.send(batch, floor=4) if hasattr(self, 'send') else None
        except Exception as err:
            self.trace.append({'kind': 'lode_ask_fail', 'error': str(err)[:120]})
            return ''
        self.trace.append({'kind': 'lode_gap_ask', 'item': number, 'label': label})
        return f'Lodestar asked one targeted question about {label} before any no-match ending.'

    def gap_guard(self, forced: bool = False) -> str:
        if self.finished or self.lode_guard_rounds >= LODE_GUARD_ROUNDS or self.left() <= self.tail() + 1:
            return ''
        short = self.lode_gap_items()
        if not short:
            return ''
        self.lode_guard_rounds += 1
        number = short[0]
        if number not in self.lode_guard_broadened:
            self.lode_guard_broadened.add(number)
            fresh = self.lode_widen_once(number)
            if fresh and number not in self.lode_gap_items():
                shown = ', '.join(fresh[:5])
                return f'Lodestar broadened search for {self.items[number - 1].name} using the core phrase and saw {shown}. Re-check fits before ending.'
        asked = self.lode_ask_gap(number)
        if asked:
            return asked
        self.trace.append({'kind': 'lode_gap_guard', 'items': short, 'forced': forced})
        return ''

    def seen_rescue(self, forced: bool = False) -> str:
        if self.finished or self.lode_rescue_rounds >= LODE_RESCUE_ROUNDS or not self.roles.get('cart'):
            return ''
        if self.left() <= self.tail() + 1:
            return ''
        self.lode_rescue_rounds += 1
        keep = self.tail() + 1 + len(self.items)
        swaps: dict[str, tuple[str | None, int, str]] = {}
        for number in range(1, len(self.items) + 1):
            got = self.lode_choose(number, keep)
            if not got['winner']:
                self.trace.append({'kind': 'lode_rescue', 'found': False, 'item': number})
                return ''
            if got['winner'] != got['line']:
                swaps[got['winner']] = (got['line'], number, 'already-seen listing meets every stated need')
        if not swaps:
            return ''
        done = self.lode_apply_swaps(swaps, keep, 'Lodestar rescued a decline by carting already-seen fits')
        self.trace.append({'kind': 'lode_rescue', 'found': True, 'forced': forced, 'swaps': sorted(swaps)})
        return done

    def refuse_shield(self) -> str:
        return self.seen_rescue() or self.gap_guard()

    def ensure_nonempty_cart(self) -> str:
        if self.finished or self.cart_ids() or self.lode_empty_fills >= 2:
            return ''
        if not self.roles.get('cart') or self.left() <= self.tail():
            return ''
        keep = self.tail() + 1 + len(self.items)
        plan: dict[str, int] = {}
        for number in range(1, len(self.items) + 1):
            got = self.lode_choose(number, keep)
            if got['winner']:
                plan[got['winner']] = self.items[number - 1].qty
        if not plan:
            return ''
        self.lode_empty_fills += 1
        calls = self.cart_calls(plan, []) if hasattr(self, 'cart_calls') else None
        cart = self.roles.get('cart')
        if not calls or not cart or len(calls) + 1 > self.left():
            return ''
        for args in calls:
            faults: list[str] = []
            shaped = _shape(args, self.schemas.get(cart), 'args', faults)
            reply = None if faults else self.act(cart, shaped)
            if reply is None or self.finished:
                return ''
            self.note_cart(cart, shaped)
            self.observe(cart, reply.get('observation'))
        self.trace.append({'kind': 'lode_empty_fill', 'lines': plan})
        return f'Lodestar filled an empty cart from verified seen listings: {self.cart_text()}.'

    def lode_schema_args(self, tool: str, draft: dict[str, Any]) -> dict[str, Any]:
        """Fill required tool args from live schema only (no hardcoded tool names)."""
        schema = self.schemas.get(tool) or {}
        props = schema.get('properties') or {}
        required = list(schema.get('required') or [])
        out = dict(draft or {})
        for key in required:
            if key in out and out[key] not in (None, '', [], {}):
                continue
            spec = props.get(key) if isinstance(props.get(key), dict) else {}
            kinds = set(_kinds(spec)) if spec else set()
            if 'array' in kinds:
                out[key] = []
            elif 'object' in kinds:
                out[key] = {}
            elif 'boolean' in kinds:
                out[key] = False
            elif 'number' in kinds or 'integer' in kinds:
                out[key] = 0
            else:
                enum = spec.get('enum') if isinstance(spec, dict) else None
                out[key] = enum[0] if isinstance(enum, list) and enum else ''
            self.lode_schema_fills += 1
        return out

    def lode_call_ok(self) -> bool:
        return self.calls < LODE_CALL_CAP and self.cost < LODE_SPEND_HARD

    def lode_lane_order(self, models: list[str]) -> list[str]:
        """HEAVY -> SPARE -> LIGHT resilience order while respecting spend."""
        wanted = []
        for model in models:
            if model not in wanted:
                wanted.append(model)
        # Ensure spare sits between heavy and light when heavy was requested.
        if HEAVY in wanted and SPARE not in wanted and self.cost + HEAVY_ROOM <= LODE_SPEND_HARD:
            idx = wanted.index(HEAVY)
            wanted.insert(idx + 1, SPARE)
        if self.cost > LODE_SPEND_SOFT:
            wanted = [m if m != HEAVY else LIGHT for m in wanted]
            # de-dupe preserve order
            seen = set()
            ordered = []
            for m in wanted:
                if m not in seen:
                    seen.add(m)
                    ordered.append(m)
            wanted = ordered
            if not self.lode_soft_seen:
                self.lode_soft_seen = True
                self.trace.append({'kind': 'lode_spend_soft', 'cost': round(self.cost, 4)})
        if self.cost > LODE_SPEND_HARD:
            wanted = [LIGHT]
            if not self.lode_hard_seen:
                self.lode_hard_seen = True
                self.trace.append({'kind': 'lode_spend_hard', 'cost': round(self.cost, 4)})
        return wanted

    def think(self, messages: list[dict[str, Any]], models: list[str], max_tokens: int, tools: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
        if not self.lode_call_ok():
            self.trace.append({'kind': 'lode_call_cap', 'calls': self.calls, 'cost': round(self.cost, 4)})
            return None
        chain = self.lode_lane_order(list(models))
        last_status = None
        for model in chain:
            if self.calls >= LODE_CALL_CAP:
                return None
            if self.model_room() < CALL_FLOOR:
                self.trace.append({'kind': 'lode_late_skip', 'at': round(self.clock(), 1)})
                return None
            self.calls += 1
            tries = 0
            while True:
                message, status = self.call_model(model, messages, max_tokens, tools)
                last_status = status
                if message is not None:
                    return message
                passing = status is None or status in (402, 408, 425, 429) or (isinstance(status, int) and status >= 500)
                if not passing or tries >= 1:
                    break
                if self.model_room() < CALL_FLOOR + 1:
                    break
                pause = LODE_BACKOFF[min(tries, len(LODE_BACKOFF) - 1)]
                tries += 1
                time.sleep(pause)
            if status == 402:
                self.no_credit = True
                return None
            # Fall to next lane on timeout / empty.
            self.lode_relay_hits += 1
            self.trace.append({'kind': 'lode_lane_fall', 'from': model, 'status': status})
        if last_status == 402:
            self.no_credit = True
        return None

    def judges(self, limit: float = SPEND_SOFT) -> list[str]:
        base = super().judges(limit)
        # Soft band: keep heavy rare (~20% budget intent).
        if self.cost > LODE_SPEND_SOFT:
            return [m for m in base if m != HEAVY] or ([LIGHT] if self.cost <= LODE_SPEND_HARD else [])
        out = []
        for m in base:
            if m not in out:
                out.append(m)
            if m == HEAVY and SPARE not in out:
                out.append(SPARE)
        return out

    def decline_guard(self) -> str:
        shielded = self.refuse_shield()
        if shielded:
            return shielded
        return super().decline_guard()

    def check_cart(self, ids=None, limit: float = SPEND_SOFT) -> str:
        # Final verify immediately before checkout judging.
        note = self.final_verify_pass(False)
        text = super().check_cart(ids, limit)
        if note and text:
            return note + '\n' + text
        return note or text

    def finish(self, again: bool = False) -> str:
        if not self.finished and self.left() > 0:
            filled = self.ensure_nonempty_cart()
            if filled:
                self.trace.append({'kind': 'lode_finish_fill', 'note': filled[:160]})
            self.final_verify_pass(True)
            if self.lode_flagged:
                rescued = self.seen_rescue(True) or self.gap_guard(True)
                if rescued:
                    self.trace.append({'kind': 'lode_finish_guard', 'note': rescued[:160]})
        return super().finish(again)

    def work(self, loop_cap, spend_cap):
        # Cap episode loop budget to LODE_CALL_CAP majority-light regime.
        cap = min(int(loop_cap), LODE_CALL_CAP)
        spend = min(float(spend_cap), LODE_SPEND_HARD)
        return super().work(cap, spend)


# --- end LodeCouncil ---
