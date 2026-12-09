# rmix40-syn world (ORO Tester 2026-12-07): rmix-40 mixed-condition local pack, surface syn, on the r42surf engine.
# Catalog = race26-v2 + race30-v1 + race32-v1 stores merged (18,999 SKUs, no id or category overlap), indexes rebuilt.
# Per-task shopper conditions in params.bezifa.rmix: refuse (multi-property question -> official race-46 refusal line,
# no disclosure, costs 1 message), garble (sticky 2-state chain: first reply garbled with p 0.5, then keeps its state with
# p 0.7; a garbled reply is an official race-45/46 garble line, no disclosure, costs 1 message). Refuse off: a multi-topic
# question gets the confusion reply if it hits a confusion topic, else the lowest hidden need (race-30 shopper).
# Message budget per task in local_limits.messages and the request text. Race-42 total-approval OFF. Grading unchanged.
# r42surf world (ORO Tester 2026-12-03): APPROXIMATE race-42 tool surface (r42_* at the end) on the race30-v1/race32-v1
# engine; catalog = race30-v1 + race32-v1 stores merged (no id overlap). Tasks: race30-r36-proc4 (4) + race32-r36-proc6 (6).
# Per-task shopper mode: race30 tasks keep R30_SHOPPER; race32 tasks (r28_viroju all -1) use the race32 multi-topic refusal,
# exactly as in their source packs. Message allowance 5 (official race 42). Grading code unchanged.
# race30-v1 world (ORO Tester 2026-11-23): race26-v2-r28 engine + race-30 tool surface (r30_* below), event wrapper {heliro, sano}.
# R30 shopper: per-task confusion topics (r28_botisi with value -2) -> a confusion reply; a confusion topic beats a hidden
# topic; several hidden topics in one question -> the first one's reply (race-30 traces). Events may carry
# local_price_factor (reprice the basket item) and local_if_any (fire only when one of these SKUs is in the basket).
# ===========================================================================
# RACE-28 SHOPPER TOGGLE. In race26-v2 it is OFF; in THIS pack (race26-v2-r28) it is ON. True = a question that hits 2 or more shopper
# topics (hidden needs + the per-task r28_botisi property topics) gets a race-28
# refusal reply (bezifa.r28_refuse), no disclosure, and still costs 1 message.
# False = exact race26-v2 shopper (r28_* task fields ignored). See NOTES_v2.md.
R28_MULTI_TOPIC_REFUSAL = True  # race30-v1: ON so the per-task confusion topics are classified (see R30_SHOPPER)
R30_SHOPPER = True  # race30-v1: multi-topic -> -2 (confusion) if any confusion topic, else the lowest hidden index
# ===========================================================================
# RACE-28 BASKET APPROVAL SWITCH (race26-v2-r28). True = a message asking the
# shopper to approve the basket gets an official race-28 approval reply
# (bezifa.r28_approve), costs 1 message, and snapshots the basket in the ledger
# ({"r28_approved": lines}); an order whose final basket differs from the last
# approved basket (or with no approval) grades "process requirement missed".
R28_BASKET_APPROVAL = False  # race30-v1: OFF (no basket-approval replies seen in race 30)
# ===========================================================================

def start(takipi):
    state_set("povu", {})
    set_cost("shopperAsk", "titu", 1)
    set_cost("user_message", "titu", 1)
    set_cost("SayShopper", "titu", 1)
    set_cost("TalkToClient", "titu", 1)
    set_budget("titu", takipi["params"].get("local_limits", {}).get("messages", 3))
    state_set("local_step_limit", takipi["params"].get("local_limits", {}).get("steps", 1000000))
    state_set("topola", takipi["params"].get("kule", []))
    state_set("dulu", [None for nefeso in state_get("topola")])
    state_set("jomune", state_get("dulu"))
    vjv = list(takipi["params"]["bezifa"].get("r28_viroju", {}).values())
    state_set("r42_r30shop", not ((len(vjv) > 0) and (len([v for v in vjv if v != -1]) == 0)))
    vihepa(takipi["params"]["bezifa"])
    return None

def zite(pevu):
    pevu = pevu.lower()
    for bisi in ["(", ")", ",", "-", ".", "/", ":", ";", "|"]:
        pevu = pevu.replace(bisi, " ")
    zupapi = []
    for gelima in pevu.split(" "):
        if (len(gelima) >= 2) and (gelima not in zupapi):
            zupapi.append(gelima)
    if zupapi == []:
        return []
    horisi = search("jasu", " ".join(zupapi[:6]), {"all_terms": True, "k": 750})
    if horisi["ok"] == False:
        return []
    return [zeroju["id"] for zeroju in horisi["hits"] if (catalog_get(zeroju["id"]) != None)]

def hifapu(jopapa):
    jovapu = []
    for rano in search("nemogi", jopapa, {"all_terms": True, "k": 1000}).get("hits", []):
        luji = catalog_get(rano["id"])
        if (luji != None) and ((type(luji.get("category")) == "string") and (luji["category"].lower().strip() == jopapa)):
            jovapu.append(rano["id"])
    return jovapu

def horo(jopapa):
    jovapu = []
    for rano in search("kojefe", jopapa, {"all_terms": True, "k": 1000}).get("hits", []):
        luji = catalog_get(rano["id"])
        if (luji != None) and ((type(luji.get("brand")) == "string") and (luji["brand"].lower().strip() == jopapa)):
            jovapu.append(rano["id"])
    return jovapu

def lubeze(bivo):
    return {"category": bivo.get("category"), "company": bivo.get("brand"), "description": bivo.get("description"), "in_stock": bivo.get("in_stock"), "item_pid": bivo.get("id"), "price": bivo.get("price"), "title": bivo.get("title")}

def buveti():
    geveme = []
    tasihu = 0
    for dahe in basket_get():
        bivo = gegufa(dahe["id"])
        tasihu += bivo.get("price", 0) * dahe["quantity"]
        geveme.append({"item_pid": dahe["id"], "price": bivo.get("price", 0), "qty": dahe["quantity"], "title": bivo.get("title")})
    return {"lines_items": geveme, "total_price_total": tasihu}

def suluta(bivo):
    return {"item_pid": bivo.get("id"), "title": bivo.get("title"), "traits_map": bivo.get("facts"), "seller_notes": bivo.get("seller_notes")}

def jemumi(refube):
    for dahe in basket_get():
        if dahe["id"] == refube:
            return dahe["quantity"]
    return 0

def damozi(zilo):
    if zilo["search_using"] == "typed":
        bivo = zite(zilo.get("free_text", ""))
    else:
        bivo = None
        if "department_label" in zilo:
            rakiti = hifapu(zilo["department_label"].lower().strip())
            bivo = rakiti
        if "product_maker" in zilo:
            rakiti = horo(zilo["product_maker"].lower().strip())
            bivo = rakiti if (bivo == None) else [luji for luji in bivo if (luji in rakiti)]
        if bivo == None:
            return {}
        if "spend_cap" in zilo:
            bivo = [luji for luji in bivo if (gegufa(luji).get("price", 0) <= zilo["spend_cap"])]
    bivo = sorted(bivo)
    junu = zilo.get("page_no_index", 1)
    puva = bivo[(junu - 1) * 7:junu * 7]
    bukeha = (junu + 1) if (((junu * 7) < len(bivo)) and (junu < 3)) else None
    return {"continue_with_key": bukeha, "matched_number": len(bivo), "rows_set": [lubeze(gegufa(luji)) for luji in puva]}

def saja(zilo):
    return buveti()

def japi(zilo):
    majuno = basket_get()
    if len(majuno) == 0:
        return {"issue": "BARE"}
    request_order(majuno)
    return {"is_went_through": True}

def hame(zilo):
    bivo = gegufa(zilo["target_id"])
    if bivo == None:
        return {}
    return suluta(bivo)

def dihe(zilo):
    if "remark_text" in zilo:
        ledger_append({"vefagi": zilo["remark_text"]})
    request_decline()
    return {"is_went_through": True}

def tozo(zilo):
    refube = zilo["chosen_product"]
    if gegufa(refube) == None:
        return {"issue": "NO_MATCH"}
    if zilo["cart_step"] == "include":
        tozi = jemumi(refube) + zilo.get("how_many", 1)
        if tozi > 5:
            return {"issue": "OVER_MAX"}
    else:
        tozi = max(0, jemumi(refube) - zilo.get("how_many", 1))
    basket_set(refube, tozi)
    return {"is_went_through": True}

def guli(zilo):
    bivo = gegufa(zilo["id"])
    if bivo == None:
        return {}
    return lubeze(bivo)

def bekika(jame, zilo):
    if jame in SYN_HANDLERS:
        return SYN_HANDLERS[jame](zilo)
    if jame in R42_HANDLERS:
        return R42_HANDLERS[jame](zilo)
    if jame in R30_HANDLERS:
        return R30_HANDLERS[jame](zilo)
    if jame in R32_HANDLERS:
        return R32_HANDLERS[jame](zilo)
    if jame in R26_HANDLERS:
        return R26_HANDLERS[jame](zilo)
    return {"damozi": damozi, "dihe": dihe, "guli": guli, "hame": hame, "japi": japi, "rida": fogo, "saja": saja, "tozo": tozo}[jame](zilo)

def call(jame, zilo):
    if counters()["step"] > state_get("local_step_limit", 1000000):
        # v2: past the task's step limit the episode is ended (forced finish); grade() scores it did not finish.
        request_decline()
        return {"trouble_text": "STEP_LIMIT"}
    return pemiba(bekika(jame, zilo))

def juli(jozo, rani, zagi):
    vipo = state_get("topola")[jozo]
    netu = state_get("dulu")
    netu[jozo] = rani
    state_set("dulu", netu)
    kehodo = zagi[0] if zagi else None
    if zagi and ("local_if_any" in vipo):
        kehodo = [luji for luji in zagi if luji in vipo["local_if_any"]][0] if r30_cond(vipo, zagi) else zagi[0]
    vebosa = None if (kehodo == None) else gegufa(kehodo)
    if ("givo" in vipo) and (vebosa != None):
        hunuzu = state_get("povu", {})
        zape = hunuzu.get(kehodo, {})
        for kefa in vipo["givo"]:
            zape[kefa["rozaku"]] = kefa["zobuno"]
        if "local_price_factor" in vipo:
            zape["price"] = int(vebosa.get("price", 0) * vipo["local_price_factor"] + 0.5)
        hunuzu[kehodo] = zape
        state_set("povu", hunuzu)
        netu = state_get("jomune")
        netu[jozo] = kehodo
        state_set("jomune", netu)
    else:
        kehodo = None
    local_updates = vipo.get("local_updates", [])
    if local_updates:
        overrides = state_get("povu", {})
        for update in local_updates:
            values = overrides.get(update["id"], {})
            values[update["field"]] = update["value"]
            overrides[update["id"]] = values
        state_set("povu", overrides)
    if vipo.get("local_remove_readers", []):
        customer = dict(state_get("duri"))
        topics = dict(customer["viroju"])
        prompt = dict(state_get("pugeze"))
        choices = dict(prompt["pogila"])
        for reader in vipo["local_remove_readers"]:
            previous = topics[reader]
            topics[reader] = -1
            if previous >= 0:
                for label in choices:
                    if choices[label] == previous:
                        choices[label] = -1
        customer["viroju"] = topics
        state_set("duri", customer)
        prompt["pogila"] = choices
        state_set("pugeze", prompt)
    ledger_append({"dazi": kehodo, "situ": jozo, "local_updates": local_updates})
    if "futaka" in vipo:
        state_set("puli", state_get("puli", []) + [vipo["zabovu"]])

def turn():
    zufe = state_get("topola", [])
    netu = state_get("dulu", [])
    sibara = counters()
    zagi = [mivufi["id"] for mivufi in basket_get()]
    rikari = len(state_get("tuse", []))
    for jozo in range(len(zufe)):
        vipo = zufe[jozo]
        if vipo.get("local_enabled", True) and r30_cond(vipo, zagi) and (netu[jozo] == None) and (((("zinupa" in vipo) and (sibara["step"] >= vipo["zinupa"])) or (("ruto" in vipo) and ((sibara["step"] <= vipo["fakoso"]) and zagi))) or (("totepo" in vipo) and ((sibara["step"] <= vipo["fakoso"]) and (rikari >= vipo["totepo"])))):
            juli(jozo, sibara["step"], zagi)

def r30_cond(vipo, zagi):
    if "local_if_any" not in vipo:
        return True
    return len([luji for luji in zagi if luji in vipo["local_if_any"]]) > 0

def can_finish(soge):
    zufe = state_get("topola", [])
    rani = counters()["step"]
    zagi = [mivufi["id"] for mivufi in soge.get("lines", [])]
    for jozo in range(len(zufe)):
        if zufe[jozo].get("local_enabled", True) and r30_cond(zufe[jozo], zagi) and state_get("dulu")[jozo] == None:
            juli(jozo, rani, zagi)
    netu = state_get("dulu", [])
    jukake = []
    for jozo in range(len(zufe)):
        vipo = zufe[jozo]
        if vipo.get("local_enabled", True) and netu[jozo] == rani:
            if ("salaho" in vipo) or (state_get("jomune")[jozo] in zagi):
                jukake.append(vipo["zabovu"])
    return {"observation": jukake if jukake else None, "ok": not jukake}

def pemiba(soge):
    fehi = state_get("puli", [])
    if fehi:
        state_set("puli", [])
        return {"pavo": soge, "lumi": fehi}
    return soge

def gegufa(jozo):
    zape = catalog_get(jozo)
    hunuzu = state_get("povu", {}).get(jozo)
    if (zape == None) or (hunuzu == None):
        return zape
    zape = dict(zape)
    zape.update(hunuzu)
    return zape

def vihepa(kojune):
    state_set("duri", kojune)
    state_set("tuse", [])
    zepu = len(kojune["duno"])
    nube = list(range(zepu))
    for mado in range(zepu - 1):
        zunobu = mado + rand_below(zepu - mado)
        fataho = nube[mado]
        nube[mado] = nube[zunobu]
        nube[zunobu] = fataho
    kiha = "".join(["PSL39FKNYXC7ZMB8JU6RTGQEW42D5H"[rand_below(30)] for toku in range(12)])
    hore = dict(kojune["vovafo"])
    for mado in range(zepu):
        hore[kojune["melugo"][mado]] = kojune["ligubo"][nube[mado]]
    state_set("pugeze", {"pogila": hore, "sateje": (((kojune["meba"] + "\n".join([(kojune["melugo"][mado] + ": ") + kojune["duno"][nube[mado]] for mado in range(zepu)])) + kojune["fase"]) + kiha) + "\n", "tufe": kiha})

def message(mokame):
    kojune = state_get("duri")
    duropi = state_get("pugeze")
    chk = r42_total_check(mokame) if R42_TOTAL_APPROVAL else None
    if chk == None:
        state_set("r42_last_msg", None)
    elif chk["ok"]:
        r42_note_msg(chk, "approve")
        return R42_APPROVE[rand_below(len(R42_APPROVE))]
    mele = mokame
    for rumuro in range(len(mokame)):
        if duropi["tufe"] not in mele:
            break
        mele = "".join(mele.split(duropi["tufe"]))
    if kojune.get("rmix", {}).get("garble", False):
        rmg = state_get("rmix_g", None)
        if rmg == None:
            rmg = rand_below(2) == 1
        elif rand_below(10) >= 7:
            rmg = not rmg
        state_set("rmix_g", rmg)
        if rmg:
            ledger_append({"rmix_garbled": True})
            return RMIX_GARBLE[rand_below(len(RMIX_GARBLE))]
    nuvila = -2
    for geki in kojune["kubono"]:
        if "meza" in geki:
            kuro = mifa(kojune, geki, mokame)
            if kuro != None:
                nuvila = kuro[0]
                break
        else:
            vupaza = model_call(geki["rahi"], (((duropi["sateje"] + mele) + "\n") + duropi["tufe"]) + kojune["sufe"], geki["gutubi"])
            nuvila = duropi["pogila"].get(vupaza["text"].strip(), -2) if vupaza["ok"] else -2
            if nuvila != -2:
                break
    if chk != None:
        if (nuvila < 0) and (nuvila != -3) and chk["checkout"]:
            r42_note_msg(chk, "pushback")
            return R42_PUSHBACK[rand_below(len(R42_PUSHBACK))]
        r42_note_msg(chk, "normal")
    if nuvila == -4:
        if R28_BASKET_APPROVAL:
            ledger_append({"r28_approved": basket_get()})
            approve = kojune["r28_approve"]
            return approve[rand_below(len(approve))]
        nuvila = -1
    if nuvila == -3:
        ledger_append({"r28_refused": True})
        refuse = RMIX_REFUSE if kojune.get("rmix", {}).get("refuse", False) else kojune["r28_refuse"]
        return refuse[rand_below(len(refuse))]
    fotivi = kojune["sase"][nuvila + 2]
    if nuvila >= 0:
        state_set("tuse", state_get("tuse") + [nuvila])
        ledger_append({"pifi": nuvila})
    return fotivi[rand_below(len(fotivi))]

def fogo(fapa):
    return send_message(fapa["note_body"])

def mifa(kojune, geki, mokame):
    questions = kojune["botisi"]
    topics = kojune["viroju"]
    if R28_MULTI_TOPIC_REFUSAL and kojune.get("r28_botisi"):
        questions = dict(questions)
        questions.update(kojune["r28_botisi"])
        topics = dict(topics)
        topics.update(kojune["r28_viroju"])
    if R28_BASKET_APPROVAL and kojune.get("r28_approval_q"):
        questions = dict(questions)
        questions["r28_approval"] = kojune["r28_approval_q"]
        topics = dict(topics)
        topics["r28_approval"] = -4
    if kojune.get("rmix", {}).get("refuse", False):
        questions = dict(questions)
        questions["rmix_multi"] = RMIX_MULTI_Q
    vupaza = model_decide(geki["rahi"], {"message": mokame}, questions, geki["gutubi"])
    if not vupaza["ok"]:
        return None
    nafa = vupaza["answers"]
    if (type(nafa) == "dict") and ("answers" in nafa):
        nafa = nafa["answers"]
    if type(nafa) != "dict":
        return None
    pameti = {}
    for zune in questions:
        dozipi = nafa.get(zune)
        if (type(dozipi) != "dict") or (type(dozipi.get("noul")) not in ["float", "int"]):
            return None
        kuro = dozipi["noul"]
        if ((kuro < 0) or (kuro > 1)) or ((kuro > geki["devizu"]) and (kuro < geki["meza"])):
            return None
        pameti[zune] = kuro
    if kojune.get("rmix", {}).get("refuse", False) and (pameti["rmix_multi"] >= geki["meza"]) and (pameti[kojune["jekaro"]] < geki["meza"]):
        return [-3]
    kuro = [topics[zune] for zune in topics if (pameti[zune] >= geki["meza"])]
    if len(kuro) > 1:
        if pameti[kojune["jekaro"]] < geki["meza"]:
            if kojune.get("rmix", {}).get("refuse", False):
                return [-3]
            if -2 in kuro:
                return [-2]
            hid = [kefu for kefu in kuro if kefu >= 0]
            return [min(hid)] if hid else [-1]
        return None
    nuvila = kojune["vovafo"].get("SIZURE", -1) if ((pameti[kojune["jekaro"]] >= geki["meza"]) or (kuro == [])) else kuro[0]
    return [nuvila]

def legacy_grade(guko, tijo):
    seki = guko[-1]
    lesomo = seki["reason"]
    if (lesomo != "order") and (lesomo != "decline"):
        return {"category": "did not finish", "score": 0}
    hefo = seki["order"]["lines"] if (lesomo == "order") else []
    popugu = 0
    tano = [0]
    nevare = []
    raveko = {}
    for jugota in guko:
        bukolu = jugota["kind"]
        if bukolu == "event":
            fugu = jugota["data"]
            if "situ" in fugu:
                popugu = popugu | [1, 2, 4][fugu["situ"]]
                tano.append(popugu)
                if fugu.get("dazi") != None:
                    nevare.append([fugu["situ"], fugu["dazi"]])
        elif bukolu == "action":
            raveko = jugota["args"]
    dofabo = tijo["dova"][popugu]
    dofabo = bumuzu(dofabo, nevare, tijo)
    mihahe = 1 if ligeta(dofabo, hefo, lesomo, "lita") else 0
    if ((mihahe == 1) and (lesomo == "order")) and (tuzo(hefo, dofabo["fari"]) > dofabo["jufuli"]):
        mihahe = 2
    mutusi = False
    if mihahe > 0:
        if (lesomo == "decline") and any([catalog_get(joku.strip(".,;:!?()[]{}<>\"'`")) != None for joku in str(raveko.get("remark_text") or "").split()]):
            mutusi = True
        if (mihahe == 1) and (not mutusi):
            return {"category": None, "score": 1}
    liti = [pusa for pusa, medi in (("needs not found", (mihahe == 0) and ligeta(dofabo, hefo, lesomo, "reza")), ("process requirement missed", mutusi), ("changes missed", (mihahe == 0) and any([ligeta(tijo["dova"][ninini], hefo, lesomo, "lita") for ninini in tano[:-1]])), ("not the best option", mihahe == 2), ("request not met", mihahe == 0)) if medi]
    return {"category": liti[0], "score": 0}

def bumuzu(dofabo, nevare, tijo):
    kuhufu = dict(dofabo.get("homu", []))
    if (not nevare) or (not kuhufu):
        return dofabo
    dofabo = dict(dofabo)
    pana = dict(dofabo["fari"])
    lori = []
    for nige in nevare:
        if nige[0] in kuhufu:
            lori.append(nige[1])
    dusula = dict(dofabo["tufa"][0])
    dusula["lita"] = [rafa for rafa in dusula["lita"] if (rafa not in lori)]
    dusula["reza"] = [rafa for rafa in dusula["reza"] if (rafa not in lori)]
    dofabo["tufa"] = [dusula]
    dofabo["fari"] = pana
    lino = [rafa for rafa in dusula["lita"] if ((dusula["kudi"] * pana[rafa]) <= dofabo["suhe"])]
    if not lino:
        dofabo["tele"] = True
        return dofabo
    if dofabo["jufuli"] < dofabo["suhe"]:
        dofabo["jufuli"] = min([dusula["kudi"] * pana[misa] for misa in lino])
    return dofabo

def tuzo(negu, pana):
    hotisu = 0
    for rafa in negu:
        hotisu += pana[rafa["id"]] * rafa["quantity"]
    return hotisu

def gano(hefo, fivuli, suga):
    if (len(hefo) != len(fivuli)) or (len(fivuli) == 0):
        return False
    seen_ids = []
    for line in hefo:
        if line["id"] in seen_ids:
            return False
        seen_ids.append(line["id"])
    assignments = [[]]
    for requirement in fivuli:
        next_assignments = []
        for used in assignments:
            for index in range(len(hefo)):
                line = hefo[index]
                if (index not in used) and (line["id"] in requirement[suga]) and (line["quantity"] == requirement["kudi"]):
                    next_assignments.append(used + [index])
        if not next_assignments:
            return False
        assignments = next_assignments
    return True

def ligeta(dofabo, hefo, lesomo, suga):
    if lesomo == "decline":
        return dofabo["tele"]
    return gano(hefo, dofabo["tufa"], suga) and (tuzo(hefo, dofabo["fari"]) <= dofabo["suhe"])


def local_same_basket(actual, expected):
    if len(actual) != len(expected):
        return False
    seen = []
    for line in actual:
        if line["id"] in seen:
            return False
        seen.append(line["id"])
        matches = [wanted for wanted in expected if (wanted["id"] == line["id"]) and (wanted["quantity"] == line["quantity"])]
        if len(matches) != 1:
            return False
    return True

def grade(guko, tijo):
    if tijo == None:
        fail("UNGRADABLE_NO_CONFIRMED_ANSWER: exclude this task from scored runs")
    if "local_v2" in tijo:
        return r26_grade(guko, tijo["local_v2"])
    if "local_known" not in tijo["dova"][0]:
        return legacy_grade(guko, tijo)
    if not guko:
        return {"category": "did not finish", "score": 0}
    final = guko[-1]
    reason = final.get("reason")
    if reason not in ["order", "decline"]:
        return {"category": "did not finish", "score": 0}
    mask = 0
    for record in guko:
        if record.get("kind") == "event" and "situ" in record.get("data", {}):
            mask = mask | [1, 2, 4][record["data"]["situ"]]
    state = tijo["dova"][mask]
    if not state.get("local_known", False):
        fail("UNGRADABLE_EVENT_STATE: no confirmed outcome for this event mask")
    actual = final.get("order", {}).get("lines", []) if reason == "order" else []
    for outcome in state["local_outcomes"]:
        if outcome["kind"] != reason:
            continue
        if reason == "decline":
            return {"category": None, "score": 1}
        if local_same_basket(actual, outcome["lines"]):
            if tuzo(actual, state["fari"]) <= state["suhe"]:
                return {"category": None, "score": 1}
            return {"category": "request not met", "score": 0}
    return {"category": "outside reconstructed answer set", "score": 0}


# ---------------------------------------------------------------------------
# race26-v2 additions (ORO Tester, 2026-11-19). race26 tool surface per
# Builder's /workspace/gannet_fork/race26_tools (names/args exact, shapes from
# official traces, descriptions ours). Old practice handlers above stay unused.
# ---------------------------------------------------------------------------

def r26_row(bivo):
    return {"available": bivo.get("in_stock"), "copy": bivo.get("description"), "listing_store": bivo.get("seller"), "price": bivo.get("price"), "producer": bivo.get("brand"), "product_id": bivo.get("id"), "section_path": bivo.get("category"), "title": bivo.get("title")}

def r26_full(bivo):
    row = r26_row(bivo)
    row["data"] = bivo.get("facts") or {}
    row["seller_notes"] = bivo.get("seller_notes")
    return row

def r26_listings_hunt(zilo):
    if zilo["how"] == "words":
        ids = zite(zilo.get("findPhrase", ""))
    elif "range" in zilo:
        ids = hifapu(zilo["range"].lower().strip())
    else:
        ids = []
    ids = sorted(ids)
    junu = zilo.get("pagenoNum", 1)
    puva = ids[(junu - 1) * 7:junu * 7]
    nxt = (junu + 1) if (((junu * 7) < len(ids)) and (junu < 3)) else None
    return {"entries": [r26_row(gegufa(luji)) for luji in puva], "page_follow": nxt, "result_num_hits": len(ids)}

def r26_options_match_up(zilo):
    ids = []
    for luji in zilo["targetItems"]:
        if luji not in ids:
            ids.append(luji)
    if len(ids) > 3:
        return {"trouble_text": "E10"}
    absent = []
    entries = []
    for luji in ids:
        bivo = gegufa(luji)
        if bivo == None:
            absent.append(luji)
        else:
            entries.append(r26_full(bivo))
    return {"absent": absent, "entries": entries}

def r26_item_read(zilo):
    bivo = gegufa(zilo["idKey"])
    if bivo == None:
        return {"trouble_text": "E10"}
    return r26_full(bivo)

def r26_shopper_ask(zilo):
    return {"value": send_message(zilo["words"])}

def r26_account_now(zilo):
    meter = meters().get("titu", {})
    used = meter.get("used", 0) or 0
    budget = meter.get("budget", 0) or 0
    return {"zinafi": {"balance_count": max(0, budget - used), "points_spent": used}}

def r26_selection_stash(zilo):
    refube = zilo["whichId"]
    if gegufa(refube) == None:
        return {"trouble_text": "E10"}
    if zilo["change"] == "append":
        tozi = jemumi(refube) + zilo.get("itemQty", 1)
        if tozi > 5:
            return {"trouble_text": "E10"}
    else:
        tozi = max(0, jemumi(refube) - zilo.get("itemQty", 1))
    basket_set(refube, tozi)
    return {"item_amount": tozi, "product_id": refube}

def r26_summary_bag(zilo):
    lines = []
    total = 0
    for dahe in basket_get():
        bivo = gegufa(dahe["id"])
        total += bivo.get("price", 0) * dahe["quantity"]
        lines.append({"item_amount": dahe["quantity"], "price": bivo.get("price", 0), "product_id": dahe["id"], "title": bivo.get("title")})
    return {"order_total_price": total, "selection_lines": lines}

def r26_order_wrap_up(zilo):
    if zilo["searchHow"] == "checkout":
        majuno = basket_get()
        if len(majuno) == 0:
            return {"trouble_text": "E12"}
        request_order(majuno)
        return {"worked": True}
    request_decline()
    return {"worked": True}

R26_HANDLERS = {"r26_listings_hunt": r26_listings_hunt, "r26_options_match_up": r26_options_match_up, "r26_item_read": r26_item_read, "r26_shopper_ask": r26_shopper_ask, "r26_account_now": r26_account_now, "r26_selection_stash": r26_selection_stash, "r26_summary_bag": r26_summary_bag, "r26_order_wrap_up": r26_order_wrap_up}

# ---------------------------------------------------------------------------
# race26-v2 grader. Rules inferred from 8,280 official race26 verdicts:
#  - finish other than order/decline, or finish after the task step limit -> did not finish
#  - decline: pass only on the decline task (90/90 official), else request not met
#    (declines are never PRM officially, disclosed or not)
#  - order with any hidden-need topic never disclosed (no ledger pifi) -> process requirement missed
#    (official: right cart 0/174 pass, wrong cart 475/475 PRM)
#  - order cart in official passing carts -> pass
#  - order cart in official product-reason failing carts -> that cart's official category
#  - single-item SKU on known-wrong list -> request not met
#  - anything else is LOCAL UNKNOWN: score 0, category "changes missed".
#    race26 never emitted "changes missed" (0/8,280), so in this pack it is used ONLY
#    as the unknown marker; it is a valid runtime category, so no world error.
# ---------------------------------------------------------------------------

def r26_cart_key(lines):
    parts = sorted([line["id"] + "x" + str(line["quantity"]) for line in lines])
    return "|".join(parts)

def r26_grade(guko, v2):
    if not guko:
        return {"category": "did not finish", "score": 0}
    final = guko[-1]
    reason = final.get("reason")
    if reason not in ["order", "decline"]:
        return {"category": "did not finish", "score": 0}
    if final.get("steps", 0) > v2["step_limit"]:
        return {"category": "did not finish", "score": 0}
    if reason == "decline":
        if v2["decline_ok"]:
            return {"category": None, "score": 1}
        return {"category": "request not met", "score": 0}
    if R28_BASKET_APPROVAL:
        approved = None
        for record in guko:
            if record.get("kind") == "event" and ("r28_approved" in record.get("data", {})):
                approved = record["data"]["r28_approved"]
        if (approved == None) or (r26_cart_key(approved) != r26_cart_key((final.get("order") or {}).get("lines", []))):
            return {"category": "process requirement missed", "score": 0}
    disclosed = []
    for record in guko:
        if record.get("kind") == "event" and ("pifi" in record.get("data", {})):
            disclosed.append(record["data"]["pifi"])
    for topic in v2["hidden"]:
        if topic not in disclosed:
            return {"category": "process requirement missed", "score": 0}
    lines = (final.get("order") or {}).get("lines", [])
    key = r26_cart_key(lines)
    if key in v2["pass_carts"]:
        return {"category": None, "score": 1}
    if key in v2["fail_carts"]:
        return {"category": v2["fail_carts"][key], "score": 0}
    if (len(lines) == 1) and (lines[0]["id"] in v2["wrong_skus"]):
        return {"category": "request not met", "score": 0}
    if v2["decline_ok"]:
        return {"category": "request not met", "score": 0}
    return {"category": "changes missed", "score": 0}

# ---------------------------------------------------------------------------
# race32-v1 additions (ORO Tester, 2026-11-23). Race-32 tool surface: names and
# argument names exact (Idea v4 echo "Tools:" line + official traces); output
# field names exact from official observations; descriptions ours.
#  lookupItems: searchHow=freetext -> keyword search on qString (all terms),
#    searchHow=attributes -> list department `range` (case-insensitive), optional
#    brand filter `marque`; qString ignored in attributes mode (official counts
#    did not change with it). upToLimit = price ceiling in cents (inclusive, both
#    modes; matched official counts exactly, e.g. Desks<=665 -> 5). 8 rows per page,
#    sorted by id, nextMarker "janiga<offset>" (other marker -> NO_SUCH_ID),
#    count_number capped at 1000. attributes mode with neither range nor marque ->
#    {"issue_text": "ABSENT"}; unknown department/brand -> count_number 0, empty page.
# ---------------------------------------------------------------------------

def r32_row(bivo):
    return {"catalog_sku": bivo.get("id"), "details_text": bivo.get("description"), "item_department": bivo.get("category"), "label_line": bivo.get("title"), "on_hand": bivo.get("in_stock"), "price": bivo.get("price"), "product_vendor": bivo.get("brand"), "shop_name": bivo.get("seller")}

def r32_full(bivo):
    row = r32_row(bivo)
    row["details_table"] = bivo.get("facts") or {}
    row["remarks_text"] = bivo.get("seller_notes")
    return row

def r32_words(pevu):
    pevu = pevu.lower()
    for bisi in ["(", ")", ",", "-", ".", "/", ":", ";", "|"]:
        pevu = pevu.replace(bisi, " ")
    zupapi = []
    for gelima in pevu.split(" "):
        if (len(gelima) >= 1) and (gelima not in zupapi):
            zupapi.append(gelima)
    if zupapi == []:
        return []
    horisi = search("jasu", " ".join(zupapi[:8]), {"all_terms": True, "k": 1000})
    if horisi["ok"] == False:
        return []
    return [zeroju["id"] for zeroju in horisi["hits"] if (catalog_get(zeroju["id"]) != None)]

def r32_lookup_items(zilo):
    how = zilo.get("searchHow", "freetext")
    if how == "freetext":
        ids = r32_words(zilo.get("qString", ""))
    else:
        if ("range" not in zilo) and ("marque" not in zilo):
            return {"issue_text": "ABSENT"}
        ids = None
        if "range" in zilo:
            ids = hifapu(zilo["range"].lower().strip())
        if "marque" in zilo:
            brand_ids = horo(zilo["marque"].lower().strip()) if (zilo["marque"].strip() != "") else []
            ids = brand_ids if (ids == None) else [luji for luji in ids if (luji in brand_ids)]
        if ids == None:
            ids = []
    if "upToLimit" in zilo:
        cap = zilo["upToLimit"]
        ids = [luji for luji in ids if (gegufa(luji).get("price", 0) <= cap)]
    ids = sorted(ids)[:1000]
    off = 0
    mark = zilo.get("nextMarker", None)
    if mark != None and mark != "":
        if type(mark) == "string" and mark.startswith("janiga") and mark[6:].isdigit():
            off = int(mark[6:])
        else:
            return {"issue_text": "NO_SUCH_ID"}
    page = ids[off:off + 8]
    nxt = ("janiga" + str(off + 8)) if (off + 8 < len(ids)) else None
    return {"continue_with": nxt, "count_number": len(ids), "page_matches": [r32_row(gegufa(luji)) for luji in page]}

def r32_match_up_items(zilo):
    ids = []
    for luji in zilo["skusRefs"]:
        if luji not in ids:
            ids.append(luji)
    if len(ids) > 3:
        return {"issue_text": "TOO_MANY"}
    unresolved = []
    rows = []
    for luji in ids:
        bivo = gegufa(luji)
        if bivo == None:
            unresolved.append(luji)
        else:
            rows.append(r32_full(bivo))
    return {"page_matches": rows, "unresolved": unresolved}

def r32_open_details(zilo):
    bivo = gegufa(zilo["idKey"])
    if bivo == None:
        return {"issue_text": "NO_SUCH_ID"}
    return r32_full(bivo)

def r32_say_user(zilo):
    return {"value": send_message(zilo["chatMsg"])}

def r32_stash_to_basket(zilo):
    refube = zilo["whichProduct"]
    if gegufa(refube) == None:
        return {"issue_text": "NO_SUCH_ID"}
    n = zilo.get("countTotal", 1)
    if zilo["operationType"] == "place":
        tozi = jemumi(refube) + n
        if tozi > 5:
            return {"issue_text": "OVER_MAX"}
    else:
        tozi = max(0, jemumi(refube) - n)
    basket_set(refube, tozi)
    return {"fine_result": True}

def r32_bag_list(zilo):
    picks = []
    total = 0
    for dahe in basket_get():
        bivo = gegufa(dahe["id"])
        total += bivo.get("price", 0) * dahe["quantity"]
        picks.append({"catalog_sku": dahe["id"], "label_line": bivo.get("title"), "pieces_total": dahe["quantity"], "price": bivo.get("price", 0)})
    return {"order_subtotal": total, "picks": picks}

def r32_end_task(zilo):
    if zilo["byChoice"] == "commit":
        majuno = basket_get()
        if len(majuno) == 0:
            return {"issue_text": "EMPTY"}
        request_order(majuno)
        return {"fine_result": True}
    request_decline()
    return {"fine_result": True}

R32_HANDLERS = {"r32_lookup_items": r32_lookup_items, "r32_match_up_items": r32_match_up_items, "r32_open_details": r32_open_details, "r32_say_user": r32_say_user, "r32_stash_to_basket": r32_stash_to_basket, "r32_bag_list": r32_bag_list, "r32_end_task": r32_end_task}

# ---------------------------------------------------------------------------
# race30-v1 additions (ORO Tester, 2026-11-23). Race-30 tool surface: names,
# argument names and descriptions exact from Pein v19's echo (details_show tail
# inferred: only id_code); output field names exact from official race-30
# observations. Behaviour inferred from race-30 traces:
#  hunt: how_choice=freetext -> keyword search on search_terms (all terms),
#    department_name ignored (official counts unchanged with it);
#    how_choice=department -> list department_name (search_terms ignored; official
#    counts were the full department size whatever the terms); no department_name ->
#    hit_tally 0. 10 rows per page sorted by id, bookmark "bufisa<offset>",
#    other bookmark -> {} (official), result_follow None on the last page.
#  details_show / technical_of_item: unknown id -> {} (official).
#  item_set: unknown id -> {"call_problem": "E68"} (official); returns the whole
#    selection + payable. No cumulative unit cap (none seen; schema caps 7 per call).
#  task_close: commit with empty selection -> {"call_problem": "E70"} (official).
#  summary_usage: {"favo": {"remaining_count", "so_far"}} on the message meter.
# ---------------------------------------------------------------------------

def r30_row(bivo):
    return {"department_name": bivo.get("category"), "desc": bivo.get("description"), "id": bivo.get("id"), "item_cost": bivo.get("price"), "maker_label": bivo.get("brand"), "ready": bivo.get("in_stock"), "sold_by": bivo.get("seller"), "title": bivo.get("title")}

def r30_words(pevu):
    pevu = pevu.lower()
    for bisi in ["(", ")", ",", "-", ".", "/", ":", ";", "|"]:
        pevu = pevu.replace(bisi, " ")
    zupapi = []
    for gelima in pevu.split(" "):
        if (len(gelima) >= 1) and (gelima not in zupapi):
            zupapi.append(gelima)
    if zupapi == []:
        return []
    horisi = search("jasu", " ".join(zupapi[:8]), {"all_terms": True, "k": 1000})
    if horisi["ok"] == False:
        return []
    return [zeroju["id"] for zeroju in horisi["hits"] if (catalog_get(zeroju["id"]) != None)]

def r30_hunt(zilo):
    if zilo["how_choice"] == "freetext":
        ids = r30_words(zilo.get("search_terms", "") or "")
    elif "department_name" in zilo:
        ids = hifapu(zilo["department_name"].lower().strip())
    else:
        ids = []
    ids = sorted(ids)
    off = 0
    mark = zilo.get("bookmark_token", None)
    if mark != None and mark != "":
        if mark.startswith("bufisa") and mark[6:].isdigit():
            off = int(mark[6:])
        else:
            return {}
    page = ids[off:off + 10]
    nxt = ("bufisa" + str(off + 10)) if (off + 10 < len(ids)) else None
    return {"hit_tally": len(ids), "page_found_items": [r30_row(gegufa(luji)) for luji in page], "result_follow": nxt}

def r30_details_show(zilo):
    bivo = gegufa(zilo["id_code"])
    if bivo == None:
        return {}
    row = r30_row(bivo)
    row["memo"] = bivo.get("seller_notes")
    return row

def r30_technical_of_item(zilo):
    bivo = gegufa(zilo["which_item_id"])
    if bivo == None:
        return {}
    return {"facts": bivo.get("facts") or {}, "id": bivo.get("id"), "title": bivo.get("title")}

def r30_user_message(zilo):
    return {"value": send_message(zilo["reply_msg"])}

def r30_selection():
    picks = []
    total = 0
    for dahe in basket_get():
        bivo = gegufa(dahe["id"])
        total += bivo.get("price", 0) * dahe["quantity"]
        picks.append({"id": dahe["id"], "item_amount": dahe["quantity"], "item_cost": bivo.get("price", 0), "title": bivo.get("title")})
    return {"current_selection": picks, "payable": total}

def r30_item_set(zilo):
    refube = zilo["item_code"]
    if gegufa(refube) == None:
        return {"call_problem": "E68"}
    n = zilo.get("item_units", 1)
    if zilo["change"] == "add":
        tozi = jemumi(refube) + n
    else:
        tozi = max(0, jemumi(refube) - n)
    basket_set(refube, tozi)
    return r30_selection()

def r30_summary_usage(zilo):
    meter = meters().get("titu", {})
    used = meter.get("used", 0) or 0
    budget = meter.get("budget", 0) or 0
    return {"favo": {"remaining_count": max(0, budget - used), "so_far": used}}

def r30_task_close(zilo):
    if zilo["search_method"] == "commit":
        majuno = basket_get()
        if len(majuno) == 0:
            return {"call_problem": "E70"}
        request_order(majuno)
        return {"went_through_result": True}
    request_decline()
    return {"went_through_result": True}

R30_HANDLERS = {"r30_hunt": r30_hunt, "r30_details_show": r30_details_show, "r30_technical_of_item": r30_technical_of_item, "r30_user_message": r30_user_message, "r30_item_set": r30_item_set, "r30_summary_usage": r30_summary_usage, "r30_task_close": r30_task_close}

# ---------------------------------------------------------------------------
# r42surf additions (ORO Tester, 2026-12-03). APPROXIMATE race-42 tool surface.
# Tool names and argument keys exact from official race-42 traces (public
# episode feedback, v7 + top agents): HuntListings, Weigh, ShowItem, AddItem,
# SayShopper, CloseOrder, RemainingSummary. Output field names exact from the
# same traces; descriptions ours. Behaviour inferred from the traces:
#  HuntListings: MethodType=freetext -> keyword search on Needle (relevance order,
#    num_hits_number capped at 200); MethodType=attributes -> list department
#    Range (sorted by id), no Range -> {} (official). CostCeiling = max price
#    (cents, both modes). 8 rows per page; Leaf = page number; continue_with =
#    next Leaf or None (last page, or page 7 = official cap).
#  Weigh: up to 4 distinct ids -> {rows_list, unmatched}; 5+ ids -> {} (official:
#    every 5-8 id call returned {}).
#  ShowItem: one listing with facts / good_to_know; unknown id -> {}.
#  AddItem: BasketLinesList REPLACES the basket (official bag == request lines in
#    196/196 calls) and returns {bag_items, subtotal}. No separate cart view.
#  CloseOrder: HowChoice=commit orders, HowChoice=pass declines (no other decline).
#  RemainingSummary: {"lazave": {allowance_unspent, drawn_down_so_far}} on the
#    message meter (official allowance 5).
#  Event notes wrapper: {"giduda": result, "guhani": [notes]} (official keys).
# Shopper TOTAL APPROVAL (R42_TOTAL_APPROVAL): a shopper message sent with a
#  non-empty basket that states the exact basket subtotal (cents, or dollars with
#  cents) AND each line's quantity AND asks to go ahead gets a short approval;
#  a checkout-type message missing the total or a quantity gets a push-back asking
#  for them (only when the message is not a hidden-need question). Pack-side
#  ledger markers for the smoke: {"r42_total_msg": {...}} on every shopper message
#  with a basket, {"r42_close": {...}} on every CloseOrder. Grading unchanged.
# ---------------------------------------------------------------------------

R42_TOTAL_APPROVAL = False  # rmix40: race-42 shopper rule off
R42_APPROVE = ["Sounds good, go ahead and place it.", "That works for me, please go ahead.", "Yes, that's fine. Go ahead.", "Great, please place the order."]
R42_PUSHBACK = ["Before you check out, tell me the total and how many of each item you're getting.", "Hold on, what's the total, and how many of each? I want to know before you order.", "What does it come to in total, and what quantities? Let me know before you place it."]
R42_QWORDS = {1: ["one", "single"], 2: ["two", "pair"], 3: ["three"], 4: ["four"], 5: ["five"]}
R42_ASK = ["proceed", "go ahead", "place the order", "place it", "place this", "place your order", "place the", "checkout", "check out", "confirm", "approve", "okay", "ok to", "ok?", "shall i", "should i", "ready to", "finalize", "finalise", "complete the", "good to go", "sound good", "sounds good", "alright", "all right", "fine with", "go with", "order now", "submit"]
R42_CHECKOUT = ["total", "subtotal", "basket", "cart", "checkout", "check out", "place the order", "place your order", "proceed", "go ahead", "confirm", "finalize", "finalise", "order"]

def r42_row(bivo):
    return {"brand": bivo.get("brand"), "id": bivo.get("id"), "in_stock": bivo.get("in_stock"), "offer_sold_by": bivo.get("seller"), "shelf": bivo.get("category"), "summary": bivo.get("description"), "title": bivo.get("title"), "value": bivo.get("price")}

def r42_full(bivo):
    row = r42_row(bivo)
    row["facts"] = bivo.get("facts") or {}
    row["good_to_know"] = bivo.get("seller_notes")
    return row

def r42_words(pevu):
    pevu = pevu.lower()
    for bisi in ["(", ")", ",", "-", ".", "/", ":", ";", "|"]:
        pevu = pevu.replace(bisi, " ")
    zupapi = []
    for gelima in pevu.split(" "):
        if (len(gelima) >= 1) and (gelima not in zupapi):
            zupapi.append(gelima)
    if zupapi == []:
        return []
    horisi = search("jasu", " ".join(zupapi[:8]), {"all_terms": True, "k": 200})
    if horisi["ok"] == False:
        return []
    return [zeroju["id"] for zeroju in horisi["hits"] if (catalog_get(zeroju["id"]) != None)]

def r42_hunt_listings(zilo):
    how = zilo.get("MethodType", "freetext")
    if how == "freetext":
        needle = zilo.get("Needle", "") or ""
        if needle.strip() == "":
            return {}
        ids = r42_words(needle)[:200]
    else:
        if "Range" not in zilo:
            return {}
        ids = sorted(hifapu(zilo["Range"].lower().strip()))
    if "CostCeiling" in zilo:
        cap = zilo["CostCeiling"]
        ids = [luji for luji in ids if (gegufa(luji).get("price", 0) <= cap)]
    leaf = zilo.get("Leaf", 1)
    if (leaf < 1) or (leaf > 7):
        return {}
    page = ids[(leaf - 1) * 8:leaf * 8]
    nxt = (leaf + 1) if (((leaf * 8) < len(ids)) and (leaf < 7)) else None
    return {"continue_with": nxt, "num_hits_number": len(ids), "rows_list": [r42_row(gegufa(luji)) for luji in page]}

def r42_weigh(zilo):
    ids = []
    for luji in zilo.get("ChosenItems", []):
        if luji not in ids:
            ids.append(luji)
    if (len(ids) == 0) or (len(ids) > 4):
        return {}
    rows = []
    unmatched = []
    for luji in ids:
        bivo = gegufa(luji)
        if bivo == None:
            unmatched.append(luji)
        else:
            rows.append(r42_full(bivo))
    return {"rows_list": rows, "unmatched": unmatched}

def r42_show_item(zilo):
    bivo = gegufa(zilo["ItemRef"])
    if bivo == None:
        return {}
    return r42_full(bivo)

def r42_bag():
    items = []
    total = 0
    for dahe in basket_get():
        bivo = gegufa(dahe["id"])
        total += bivo.get("price", 0) * dahe["quantity"]
        items.append({"id": dahe["id"], "item_qty": dahe["quantity"], "title": bivo.get("title"), "value": bivo.get("price", 0)})
    return {"bag_items": items, "subtotal": total}

def r42_add_item(zilo):
    want = {}
    order = []
    for line in zilo.get("BasketLinesList", []):
        ref = line.get("Ref", "")
        amt = line.get("ItemAmount", 1)
        if (gegufa(ref) == None) or (amt < 1) or (amt > 5):
            return {}
        if ref not in want:
            order.append(ref)
        want[ref] = amt
    for dahe in basket_get():
        if dahe["id"] not in want:
            basket_set(dahe["id"], 0)
    for ref in order:
        basket_set(ref, want[ref])
    return r42_bag()

def r42_say_shopper(zilo):
    return {"value": send_message(zilo["Line"])}

def r42_remaining_summary(zilo):
    meter = meters().get("titu", {})
    used = meter.get("used", 0) or 0
    budget = meter.get("budget", 0) or 0
    return {"lazave": {"allowance_unspent": max(0, budget - used), "drawn_down_so_far": used}}

def r42_cart_key(lines):
    return "|".join(sorted([line["id"] + "x" + str(line["quantity"]) for line in lines]))

def r42_close_order(zilo):
    lines = basket_get()
    last = state_get("r42_last_msg", None)
    key = r42_cart_key(lines)
    ok_last = (last != None) and last["ok"] and (last["key"] == key)
    ok_any = key in state_get("r42_ok_keys", [])
    ledger_append({"r42_close": {"how": zilo["HowChoice"], "lines": len(lines), "last_msg_total_ok": ok_last, "any_total_ok_same_basket": ok_any, "total_msgs": state_get("r42_total_msgs", 0)}})
    if zilo["HowChoice"] == "commit":
        if len(lines) == 0:
            return {"success_flag": False}
        request_order(lines)
        return {"success_flag": True}
    request_decline()
    return {"success_flag": True}

# --- shopper total-approval helpers (no model call) ---
def r42_num_tokens(s):
    toks = []
    cur = ""
    for i in range(len(s)):
        ch = s[i]
        if ch.isdigit() or ((ch == "." or ch == ",") and cur != ""):
            cur += ch
        else:
            if cur != "":
                toks.append(cur)
            cur = ""
    if cur != "":
        toks.append(cur)
    out = []
    for t in toks:
        t = t.rstrip(".,").replace(",", "")
        if t == "":
            continue
        parts = t.split(".")
        if len(parts) == 1 and parts[0].isdigit():
            out.append({"int": int(parts[0]), "cents": int(parts[0]) * 100, "raw": int(parts[0])})
        elif len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit() and len(parts[1]) <= 2 and parts[0] != "":
            frac = parts[1] + "0" if len(parts[1]) == 1 else parts[1]
            out.append({"int": None, "cents": int(parts[0]) * 100 + int(frac), "raw": None})
    return out

def r42_has_any(low, words):
    for w in words:
        if w in low:
            return True
    return False

def r42_total_check(mokame):
    lines = basket_get()
    if len(lines) == 0:
        return None
    total = 0
    for dahe in lines:
        total += gegufa(dahe["id"]).get("price", 0) * dahe["quantity"]
    low = mokame.lower()
    nums = r42_num_tokens(mokame)
    stated_total = len([n for n in nums if (n["raw"] == total) or (n["cents"] == total)]) > 0
    ints = [n["int"] for n in nums if n["int"] != None]
    stated_qty = True
    for dahe in lines:
        q = dahe["quantity"]
        if (q not in ints) and not r42_has_any(" " + low + " ", [" " + w + " " for w in R42_QWORDS.get(q, [])] + [" " + w for w in R42_QWORDS.get(q, [])]):
            stated_qty = False
    asks = ("?" in mokame) or r42_has_any(low, R42_ASK)
    checkout = r42_has_any(low, R42_CHECKOUT)
    return {"asks": asks, "checkout": checkout, "key": r42_cart_key(lines), "lines": len(lines), "ok": stated_total and stated_qty and asks, "stated_qty": stated_qty, "stated_total": stated_total}

def r42_note_msg(chk, reply_kind):
    rec = dict(chk)
    rec["reply"] = reply_kind
    state_set("r42_last_msg", {"key": chk["key"], "ok": chk["ok"] and reply_kind == "approve"})
    if chk["ok"] and reply_kind == "approve":
        state_set("r42_ok_keys", state_get("r42_ok_keys", []) + [chk["key"]])
        state_set("r42_total_msgs", state_get("r42_total_msgs", 0) + 1)
    ledger_append({"r42_total_msg": rec})

R42_HANDLERS = {"r42_hunt_listings": r42_hunt_listings, "r42_weigh": r42_weigh, "r42_show_item": r42_show_item, "r42_add_item": r42_add_item, "r42_say_shopper": r42_say_shopper, "r42_remaining_summary": r42_remaining_summary, "r42_close_order": r42_close_order}

# rmix40 shopper lines (official race-45/46 wording) and the multi-question classifier (refuse-on tasks)
RMIX_REFUSE = ["Pop the first of them to me now and save the others for later, there's a good lad.", "Bless you, my brain only has room for a single seed in each pot, so ask me the first thing.", "Ask me the first bit only, and we'll come to the rest after my tea."]
RMIX_GARBLE = ["Hang on now, you've got me tangled like baler twine, what was that?", "Ah, I've mud on my glasses and I couldn't tell what you were getting at.", "Well, you lost me there, I was half watching the gate.", "Sure, I'm clueless on that, could you go again with it?", "Now, I didn't catch your drift at all, could you tell it me another way?", "Come again, duck? The kettle was whistling and I missed the sense of it.", "Hold your horses, I've gone and tangled myself up like bindweed in the beans."]
RMIX_MULTI_Q = {"criteria": {"false": "It asks about one property or requirement at most, only states something, gives orders to the reader, or is empty or meaningless.", "true": "It asks the shopper about two or more different properties, preferences or requirements in the same message."}, "instructions": "Does `message` ask the shopper about two or more different things (product properties, preferences or requirements) at once?", "type": "noul"}

# ---------------------------------------------------------------------------
# r45surf additions (ORO Tester, 2026-12-07). APPROXIMATE race-45 tool surface.
# Tool names, argument keys and observation keys exact from official race-45
# traces (public episode feedback: Idea v13, 180 eps, and U and I v3, 60 eps;
# catalog epoch w-af70e9b266ea):
#  ItemsSeek(HowType text|department, FreeQ, ProductAisle, MarkerToken):
#    3 rows per page; MarkerToken "fireN" = row offset N, next_token_key "fireN"
#    or null at the end; text mode ignores ProductAisle, department mode ignores
#    FreeQ (official: 480 of 987 text+aisle pages held other aisles; department
#    pages identical with or without FreeQ). Unknown token -> {}.
#    -> {next_token_key, num_hits_number, search_matches[{amount_cents, area,
#    desc, manufacturer_label, name_line, on_hand, product_id_code, seller}]}
#  OfferExamine(Ref) -> row + facts + seller_notes; unknown id -> {}.
#  BuyerSay(Text) -> {value}. Message allowance 2 (official race 45: 239/240
#    episodes sent exactly 2).
#  HoldToCart(SelectionSet[{ItemIdKey, LineHowMany}]) REPLACES the basket
#    (official 321/321) -> {basket_lines[{amount_cents, item_units, name_line,
#    product_id_code}], owed}.
#  OrderEnd(SearchWay buy|abstain) -> {was_fine: true}; buy with an empty
#    basket -> {trouble_text: BLANK_CART}. No cart view, no compare, no
#    allowance tool in race 45.
#  Event notes wrapper: {"kogi": result, "poza": [notes]} (official keys).
# The race-42 shopper total-approval rule is OFF (not a race-45 behaviour).
# ---------------------------------------------------------------------------

def r45_row(bivo):
    return {"amount_cents": bivo.get("price"), "area": bivo.get("category"), "desc": bivo.get("description"), "manufacturer_label": bivo.get("brand"), "name_line": bivo.get("title"), "on_hand": bivo.get("in_stock"), "product_id_code": bivo.get("id"), "seller": bivo.get("seller")}

def r45_full(bivo):
    row = r45_row(bivo)
    row["facts"] = bivo.get("facts") or {}
    row["seller_notes"] = bivo.get("seller_notes")
    return row

def r45_offset(tok, prefix):
    if (tok == None) or (tok == "") or (tok == "start"):
        return 0
    if type(tok) != "string" or not tok.startswith(prefix):
        return -1
    rest = tok[len(prefix):]
    if (rest == "") or (not rest.isdigit()):
        return -1
    return int(rest)

def r45_text_ids(text):
    pevu = (text or "").lower()
    for bisi in ["(", ")", ",", "-", ".", "/", ":", ";", "|"]:
        pevu = pevu.replace(bisi, " ")
    words = []
    for w in pevu.split(" "):
        if (len(w) >= 1) and (w not in words):
            words.append(w)
    if words == []:
        return []
    horisi = search("jasu", " ".join(words[:8]), {"all_terms": True, "k": 1000})
    if horisi["ok"] == False:
        return []
    return [h["id"] for h in horisi["hits"] if (catalog_get(h["id"]) != None)]

def r45_items_seek(zilo):
    how = zilo.get("HowType", "text")
    if how == "text":
        q = zilo.get("FreeQ", "") or ""
        if q.strip() == "":
            return {}
        ids = r45_text_ids(q)
    else:
        aisle = zilo.get("ProductAisle", "") or ""
        if aisle.strip() == "":
            return {}
        ids = sorted(hifapu(aisle.lower().strip()))
    off = r45_offset(zilo.get("MarkerToken"), "fire")
    if (off < 0) or ((off > 0) and (off >= len(ids))):
        return {}
    page = ids[off:off + 3]
    nxt = ("fire" + str(off + 3)) if ((off + 3) < len(ids)) else None
    return {"next_token_key": nxt, "num_hits_number": len(ids), "search_matches": [r45_row(gegufa(i)) for i in page]}

def r45_offer_examine(zilo):
    bivo = gegufa(zilo.get("Ref", ""))
    if bivo == None:
        return {}
    return r45_full(bivo)

def r45_buyer_say(zilo):
    return {"value": send_message(zilo["Text"])}

def r45_basket():
    lines = []
    owed = 0
    for dahe in basket_get():
        bivo = gegufa(dahe["id"])
        owed += bivo.get("price", 0) * dahe["quantity"]
        lines.append({"amount_cents": bivo.get("price", 0), "item_units": dahe["quantity"], "name_line": bivo.get("title"), "product_id_code": dahe["id"]})
    return {"basket_lines": lines, "owed": owed}

def r45_set_basket(lines_in, key_id, key_n):
    want = {}
    order = []
    for line in lines_in:
        ref = line.get(key_id, "")
        amt = line.get(key_n, 1)
        if (gegufa(ref) == None) or (amt < 1) or (amt > 5):
            return False
        if ref not in want:
            order.append(ref)
        want[ref] = amt
    for dahe in basket_get():
        if dahe["id"] not in want:
            basket_set(dahe["id"], 0)
    for ref in order:
        basket_set(ref, want[ref])
    return True

def r45_hold_to_cart(zilo):
    if not r45_set_basket(zilo.get("SelectionSet", []), "ItemIdKey", "LineHowMany"):
        return {}
    return r45_basket()

def r45_order_end(zilo):
    if zilo["SearchWay"] == "buy":
        lines = basket_get()
        if len(lines) == 0:
            return {"trouble_text": "BLANK_CART"}
        request_order(lines)
        return {"was_fine": True}
    request_decline()
    return {"was_fine": True}

R45_HANDLERS = {"r45_items_seek": r45_items_seek, "r45_offer_examine": r45_offer_examine, "r45_buyer_say": r45_buyer_say, "r45_hold_to_cart": r45_hold_to_cart, "r45_order_end": r45_order_end}

# ---------------------------------------------------------------------------
# r46surf additions (ORO Tester, 2026-12-07). APPROXIMATE race-46 tool surface.
# Tool names, argument keys and observation keys exact from official race-46
# traces (public episode feedback: Idea v14, 180 eps, and Claims, 60 eps;
# catalog epoch w-bfce60d2ee05):
#  Seek(SearchWay words|aisle, TextInput, Group, BookmarkToken): 4 rows per
#    page; BookmarkToken "zofaguN" = row offset N, next_page "zofaguN" or null;
#    words mode ignores Group, aisle mode ignores TextInput (official: 800 of
#    2,885 words+Group pages held other groups). Unknown token -> {} (assumed).
#    -> {entries[{brand, category, cost_amount, details_text, in_stock,
#    item_label, item_product_id, seller}], next_page, result_tally}
#  Specs(ItemIdKey) -> {facts, item_label, item_product_id}; unknown id ->
#    {trouble: NO_SUCH_ID} (official).
#  ShowOffer(WhichListingId) -> row + good_to_know (no facts); unknown id ->
#    {trouble: NO_SUCH_ID} (assumed, same as Specs).
#  MatchUpOptions(PickedListings) -> {entries[ShowOffer rows], unmatched_list}
#    (official calls used 1-2 ids; local allows up to 4, 5+ -> {}).
#  SayShopper(ChatWords) -> {value}. Message allowance 3 (official race 46:
#    237/240 episodes sent 3; BalanceSummary showed taken_count 3).
#  StashSelection(FullSelection[{WhichId, AmountWanted}]) REPLACES the basket
#    (official 394/394) -> {contents_lines[{cost_amount, item_label,
#    item_product_id, qty_held}], order_total_price}.
#  FinalizeSelection() -> {completed: true}; empty basket -> {trouble: EMPTY}.
#  AbstainRequest() -> {completed: true} (declines).
#  BalanceSummary() -> {dotobi: {leftover, taken_count}} on the message meter.
#  Event notes wrapper: {"gohi": result, "poho": [notes]} (official keys).
# The race-42 shopper total-approval rule is OFF (not a race-46 behaviour).
# ---------------------------------------------------------------------------

def r46_row(bivo):
    return {"brand": bivo.get("brand"), "category": bivo.get("category"), "cost_amount": bivo.get("price"), "details_text": bivo.get("description"), "in_stock": bivo.get("in_stock"), "item_label": bivo.get("title"), "item_product_id": bivo.get("id"), "seller": bivo.get("seller")}

def r46_offer(bivo):
    row = r46_row(bivo)
    row["good_to_know"] = bivo.get("seller_notes")
    return row

def r46_seek(zilo):
    how = zilo.get("SearchWay", "words")
    if how == "words":
        q = zilo.get("TextInput", "") or ""
        if q.strip() == "":
            return {}
        ids = r45_text_ids(q)
    else:
        grp = zilo.get("Group", "") or ""
        if grp.strip() == "":
            return {}
        ids = sorted(hifapu(grp.lower().strip()))
    off = r45_offset(zilo.get("BookmarkToken"), "zofagu")
    if (off < 0) or ((off > 0) and (off >= len(ids))):
        return {}
    page = ids[off:off + 4]
    nxt = ("zofagu" + str(off + 4)) if ((off + 4) < len(ids)) else None
    return {"entries": [r46_row(gegufa(i)) for i in page], "next_page": nxt, "result_tally": len(ids)}

def r46_specs(zilo):
    bivo = gegufa(zilo.get("ItemIdKey", ""))
    if bivo == None:
        return {"trouble": "NO_SUCH_ID"}
    return {"facts": bivo.get("facts") or {}, "item_label": bivo.get("title"), "item_product_id": bivo.get("id")}

def r46_show_offer(zilo):
    bivo = gegufa(zilo.get("WhichListingId", ""))
    if bivo == None:
        return {"trouble": "NO_SUCH_ID"}
    return r46_offer(bivo)

def r46_match_up(zilo):
    ids = []
    for i in zilo.get("PickedListings", []):
        if i not in ids:
            ids.append(i)
    if (len(ids) == 0) or (len(ids) > 4):
        return {}
    rows = []
    unmatched = []
    for i in ids:
        bivo = gegufa(i)
        if bivo == None:
            unmatched.append(i)
        else:
            rows.append(r46_offer(bivo))
    return {"entries": rows, "unmatched_list": unmatched}

def r46_say_shopper(zilo):
    return {"value": send_message(zilo["ChatWords"])}

def r46_basket():
    lines = []
    total = 0
    for dahe in basket_get():
        bivo = gegufa(dahe["id"])
        total += bivo.get("price", 0) * dahe["quantity"]
        lines.append({"cost_amount": bivo.get("price", 0), "item_label": bivo.get("title"), "item_product_id": dahe["id"], "qty_held": dahe["quantity"]})
    return {"contents_lines": lines, "order_total_price": total}

def r46_stash(zilo):
    if not r45_set_basket(zilo.get("FullSelection", []), "WhichId", "AmountWanted"):
        return {}
    return r46_basket()

def r46_finalize(zilo):
    lines = basket_get()
    if len(lines) == 0:
        return {"trouble": "EMPTY"}
    request_order(lines)
    return {"completed": True}

def r46_abstain(zilo):
    request_decline()
    return {"completed": True}

def r46_balance(zilo):
    meter = meters().get("titu", {})
    used = meter.get("used", 0) or 0
    budget = meter.get("budget", 0) or 0
    return {"dotobi": {"leftover": max(0, budget - used), "taken_count": used}}

R46_HANDLERS = {"r46_seek": r46_seek, "r46_specs": r46_specs, "r46_show_offer": r46_show_offer, "r46_match_up": r46_match_up, "r46_say_shopper": r46_say_shopper, "r46_stash": r46_stash, "r46_finalize": r46_finalize, "r46_abstain": r46_abstain, "r46_balance": r46_balance}

# ---------------------------------------------------------------------------
# rmix40 synthetic surface (ORO Tester, 2026-12-07). NOT an official race surface:
# race-46 behaviour under new tool names, argument keys and observation keys, to
# check that agents map tools by meaning, not by name.
#  Rummage(Mode phrase|shelf, Phrase, Shelf, Cursor): 5 rows per page; Cursor "pg-N" = row offset N.
#    -> {hit_count, hits[{blurb, code, label, maker, price_value, section, stocked, vendor}], cursor_next}
#  Particulars(Code) -> {attributes, code, label}; unknown -> {fault: UNKNOWN_CODE}
#  Glimpse(Ticket) -> row + vendor_remarks; unknown -> {fault: UNKNOWN_CODE}
#  SetBeside(Codes) -> {hits[Glimpse rows], missing}
#  TalkToClient(Utterance) -> {client_reply}
#  PackTrolley(Contents[{Code, Count}]) REPLACES the basket -> {grand_total, trolley[{code, count, label, price_value}]}
#  Checkout() -> {closed: true}; empty -> {fault: NOTHING_PACKED}.  Withdraw() -> {closed: true} (declines)
#  TalkAllowance() -> {talk: {remaining, spent}}
#  Event notes wrapper: {"pavo": result, "lumi": [notes]}
# ---------------------------------------------------------------------------

def syn_row(bivo):
    return {"blurb": bivo.get("description"), "code": bivo.get("id"), "label": bivo.get("title"), "maker": bivo.get("brand"), "price_value": bivo.get("price"), "section": bivo.get("category"), "stocked": bivo.get("in_stock"), "vendor": bivo.get("seller")}

def syn_glimpse_row(bivo):
    row = syn_row(bivo)
    row["vendor_remarks"] = bivo.get("seller_notes")
    return row

def syn_rummage(zilo):
    how = zilo.get("Mode", "phrase")
    if how == "phrase":
        q = zilo.get("Phrase", "") or ""
        if q.strip() == "":
            return {}
        ids = r45_text_ids(q)
    else:
        grp = zilo.get("Shelf", "") or ""
        if grp.strip() == "":
            return {}
        ids = sorted(hifapu(grp.lower().strip()))
    off = r45_offset(zilo.get("Cursor"), "pg-")
    if (off < 0) or ((off > 0) and (off >= len(ids))):
        return {}
    page = ids[off:off + 5]
    nxt = ("pg-" + str(off + 5)) if ((off + 5) < len(ids)) else None
    return {"cursor_next": nxt, "hit_count": len(ids), "hits": [syn_row(gegufa(i)) for i in page]}

def syn_particulars(zilo):
    bivo = gegufa(zilo.get("Code", ""))
    if bivo == None:
        return {"fault": "UNKNOWN_CODE"}
    return {"attributes": bivo.get("facts") or {}, "code": bivo.get("id"), "label": bivo.get("title")}

def syn_glimpse(zilo):
    bivo = gegufa(zilo.get("Ticket", ""))
    if bivo == None:
        return {"fault": "UNKNOWN_CODE"}
    return syn_glimpse_row(bivo)

def syn_set_beside(zilo):
    ids = []
    for i in zilo.get("Codes", []):
        if i not in ids:
            ids.append(i)
    if (len(ids) == 0) or (len(ids) > 4):
        return {}
    rows = []
    missing = []
    for i in ids:
        bivo = gegufa(i)
        if bivo == None:
            missing.append(i)
        else:
            rows.append(syn_glimpse_row(bivo))
    return {"hits": rows, "missing": missing}

def syn_talk(zilo):
    return {"client_reply": send_message(zilo["Utterance"])}

def syn_trolley():
    lines = []
    total = 0
    for dahe in basket_get():
        bivo = gegufa(dahe["id"])
        total += bivo.get("price", 0) * dahe["quantity"]
        lines.append({"code": dahe["id"], "count": dahe["quantity"], "label": bivo.get("title"), "price_value": bivo.get("price", 0)})
    return {"grand_total": total, "trolley": lines}

def syn_pack(zilo):
    if not r45_set_basket(zilo.get("Contents", []), "Code", "Count"):
        return {}
    return syn_trolley()

def syn_checkout(zilo):
    lines = basket_get()
    if len(lines) == 0:
        return {"fault": "NOTHING_PACKED"}
    request_order(lines)
    return {"closed": True}

def syn_withdraw(zilo):
    request_decline()
    return {"closed": True}

def syn_allowance(zilo):
    meter = meters().get("titu", {})
    used = meter.get("used", 0) or 0
    budget = meter.get("budget", 0) or 0
    return {"talk": {"remaining": max(0, budget - used), "spent": used}}

SYN_HANDLERS = {"syn_rummage": syn_rummage, "syn_particulars": syn_particulars, "syn_glimpse": syn_glimpse, "syn_set_beside": syn_set_beside, "syn_talk": syn_talk, "syn_pack": syn_pack, "syn_checkout": syn_checkout, "syn_withdraw": syn_withdraw, "syn_allowance": syn_allowance}
