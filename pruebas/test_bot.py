"""Pruebas sin internet: Metaculus y Gemini simulados. Se corren con: pytest pruebas"""

import json
import math
import os
import random
import re
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bot  # noqa: E402


def pregunta(tipo="numeric", n=200, abajo=False, arriba=False, lo=0.0, hi=100.0, cero=None, **k):
    return {"id": 1, "post_id": 10, "tipo": tipo, "titulo": "t", "descripcion": "", "criterios": "", "letra_chica": "",
            "unidad": "", "opciones": [], "min": lo, "max": hi, "cero": cero, "min_nominal": None, "max_nominal": None,
            "puntos": n + 1, "abajo_abierto": abajo, "arriba_abierto": arriba, "cierra": "", "resuelve": "2027-01-15T00:00:00Z",
            "ya_contestada": False, **k}


def revisar_cdf(q, c):
    n = q["puntos"]
    pasos = [b - a for a, b in zip(c, c[1:])]
    assert len(c) == n
    assert min(pasos) >= 0.01 / (n - 1) - 1e-8, min(pasos)
    assert max(pasos) <= 0.2 * 200 / (n - 1) + 1e-8, max(pasos)
    assert c[0] >= 0.001 - 1e-9 if q["abajo_abierto"] else c[0] == 0.0
    assert c[-1] <= 0.999 + 1e-9 if q["arriba_abierto"] else c[-1] == 1.0


def al_azar(rng, lo, hi, cero):
    centro = rng.uniform(lo - 0.3 * (hi - lo), hi + 0.3 * (hi - lo))
    escala = (hi - lo) * 10 ** rng.uniform(-4, 0.3)
    xs = sorted(centro + escala * rng.gauss(0, 1) for _ in bot.PERCENTILES)
    if cero is not None:
        xs = sorted(max(x, float(cero) + (lo - float(cero)) * 0.5) for x in xs)
    return {p: x + i * 1e-9 for i, (p, x) in enumerate(zip(bot.PERCENTILES, xs))}


def test_curvas_validas_en_miles_de_casos():
    rng = random.Random(7)
    for _ in range(4000):
        n = rng.choice([200, 200, 200, 3, 7, 12, 30, 41, 90])
        cero = rng.choice([None, None, 0.0])
        lo, hi = (rng.uniform(1, 50), rng.uniform(200, 9000)) if cero is not None else (rng.uniform(-50, 50), rng.uniform(60, 9000))
        q = pregunta(n=n, abajo=rng.random() < 0.5, arriba=rng.random() < 0.5, lo=lo, hi=hi, cero=cero)
        votos = [{"q": al_azar(rng, lo, hi, cero)} for _ in range(rng.choice([1, 2, 3]))]
        revisar_cdf(q, bot.combinar(q, votos)["continuous_cdf"])


def test_acepta_el_validador_oficial():
    oficial = pytest.importorskip("forecasting_tools.data_models.numeric_report")
    rng = random.Random(3)
    for _ in range(300):
        q = pregunta(abajo=rng.random() < 0.5, arriba=rng.random() < 0.5, lo=0, hi=500)
        c = bot.combinar(q, [{"q": al_azar(rng, 0, 500, None)}])["continuous_cdf"]
        puntos = [oficial.Percentile(percentile=y, value=500 * i / 200) for i, y in enumerate(c)]
        oficial.NumericDistribution(declared_percentiles=puntos, open_upper_bound=q["arriba_abierto"],
                                    open_lower_bound=q["abajo_abierto"], upper_bound=500, lower_bound=0,
                                    zero_point=None, cdf_size=201)


def test_la_mediana_queda_donde_debe():
    q = pregunta(lo=0, hi=100)
    c = bot.combinar(q, [{"q": dict(zip(bot.PERCENTILES, [20, 25, 32, 40, 48, 55, 60]))}])["continuous_cdf"]
    assert abs(c[80] - 0.5) < 0.02 and abs(c[40] - 0.05) < 0.02 and abs(c[120] - 0.95) < 0.02


def test_escala_logaritmica_ida_y_vuelta():
    q = pregunta(lo=1, hi=1000, cero=0)
    assert abs(bot.lugar(q, 1)) < 1e-9 and abs(bot.lugar(q, 1000) - 1) < 1e-9
    assert abs(bot.lugar(q, math.sqrt(1000)) - 0.5) < 1e-6


def test_binaria_y_opciones():
    q = pregunta("binary")
    assert bot.combinar(q, [{"p": 0.5}, {"p": 0.5}])["probability_yes"] == 0.5
    assert bot.combinar(q, [{"p": 0.99}])["probability_yes"] == 0.975
    assert bot.combinar(q, [{"p": 0.99}, {"p": 0.98}])["probability_yes"] > 0.975
    q = pregunta("multiple_choice", opciones=["A", "B", "C"])
    r = bot.combinar(q, [{"v": [1, 0, 0]}, {"v": [0.8, 0.2, 0]}])["probability_yes_per_category"]
    assert abs(sum(r.values()) - 1) < 1e-6 and min(r.values()) >= 0.009 and list(r) == ["A", "B", "C"]


def test_rechaza_respuestas_malas():
    with pytest.raises(ValueError):
        bot.validar(pregunta("binary"), {"probability": 40})
    with pytest.raises(ValueError):
        bot.validar(pregunta(), {"percentiles": {"5": 9, "10": 8, "25": 7, "50": 6, "75": 5}})
    with pytest.raises(ValueError):
        bot.validar(pregunta("multiple_choice", opciones=["Sí", "No"]), {"probabilities": {"Otra": 1}})


# ------------------------------------------------------------ recorrido completo

class Resp:
    def __init__(self, datos=None, codigo=200, texto=None, tipo="application/json"):
        self.status_code, self._d, self.ok = codigo, datos, codigo < 400
        self.text = texto if texto is not None else json.dumps(datos)
        self.content, self.headers, self.encoding = self.text.encode(), {"Content-Type": tipo}, "utf-8"

    def json(self):
        return self._d

    def iter_content(self, n):
        return (self.content[i:i + n] for i in range(0, len(self.content), n))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def cruda(i, tipo, **k):
    base = {"id": i, "type": tipo, "status": "open", "title": f"Pregunta {i}", "description": "Contexto", "fine_print": "",
            "resolution_criteria": "Según https://ejemplo.org/datos", "scheduled_close_time": (bot.datetime.now(bot.timezone.utc) + bot.timedelta(minutes=90)).isoformat(),
            "scheduled_resolve_time": "2027-01-10T00:00:00Z", "my_forecasts": {"history": [], "latest": None}, "options": None,
            "scaling": {"range_min": None, "range_max": None, "zero_point": None, "inbound_outcome_count": None}}
    return {**base, **k}


@pytest.fixture
def mundo(monkeypatch):
    esc = {"range_min": 0, "range_max": 100, "zero_point": None, "inbound_outcome_count": 200}
    posts = [
        {"id": 101, "title": "a", "question": cruda(1, "binary")},
        {"id": 102, "title": "b", "question": cruda(2, "multiple_choice", options=["Rojo", "Azul"])},
        {"id": 103, "title": "c", "question": cruda(3, "numeric", scaling=esc, open_upper_bound=True, open_lower_bound=False,
                                                     title="What will be the closing price of Acme (NASDAQ: ACME) stock?")},
        {"id": 104, "title": "d", "question": cruda(4, "discrete", scaling={**esc, "range_min": -0.5, "range_max": 10.5, "nominal_min": 0,
                                                     "nominal_max": 10, "inbound_outcome_count": 11}, open_upper_bound=False, open_lower_bound=False)},
        {"id": 105, "title": "e", "question": cruda(5, "date", scaling={**esc, "range_min": 1798761600, "range_max": 1801440000},
                                                     open_upper_bound=True, open_lower_bound=False)},
        {"id": 106, "title": "f", "question": cruda(6, "binary", my_forecasts={"latest": {"x": 1}, "history": [{"x": 1}]})},
        {"id": 107, "title": "g", "group_of_questions": {"questions": [cruda(7, "binary"), cruda(8, "binary", status="closed")]}},
        {"id": 108, "title": "h", "notebook": {}},
    ]
    estado = {"pronosticos": [], "retirados": [], "comentarios": [], "modelos": [], "torneos": [], "paginas": []}

    def metaculus(self, metodo, url, timeout=None, **k):
        if url.endswith("/posts/"):
            estado["torneos"].append(k["params"]["tournaments"])
            return Resp({"results": posts, "next": None})
        if url.endswith("/questions/forecast/"):
            estado["pronosticos"] += k["json"]
            return Resp([], 201)
        if url.endswith("/questions/withdraw/"):
            estado["retirados"] += k["json"]
            return Resp([], 201)
        if url.endswith("/comments/create/"):
            estado["comentarios"].append(k["json"])
            return Resp({}, 201)
        raise AssertionError(url)

    def gemini_get(self, url, **k):
        return Resp({"models": [{"name": f"models/{m}", "supportedGenerationMethods": ["generateContent"]} for m in
                                ["gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3-flash-preview",
                                 "gemini-3.5-flash-lite", "gemma-4-31b-it", "gemma-4-26b-a4b-it", "gemini-3.8-flash-image", "gemini-4-carbon"]]})

    def gemini_post(self, url, json=None, timeout=None):
        modelo, texto = re.search(r"models/([^:]+):", url).group(1), json["contents"][0]["parts"][0]["text"]
        estado["modelos"].append(modelo)
        if modelo == "gemini-3.6-flash":
            return Resp({"error": "PerDay"}, 429)
        if "tools" in json:
            assert modelo.startswith("gemma")
            return Resp({"candidates": [{"content": {"parts": [{"text": "El último dato es 42 (2026-12-26). SECRETO"}]},
                                         "groundingMetadata": {"webSearchQueries": ["x"], "groundingChunks": [{"web": {"title": "ejemplo.org"}}]}}]})
        if "Plan the research" in texto:
            salida = ('{"news": ["precio de acme"], "fred": ["DGS10", "; rm -rf"], '
                      '"treasury_auction": "4-Week", "wikipedia": ["Acme"]}')
        elif '"probability":' in texto:
            salida = '{"reasoning":"r","probability":0.7}'
        elif '"probabilities":' in texto:
            salida = '```json\n{"reasoning":"r","probabilities":{"Rojo":0.6,"Azul":0.4}}\n```'
        elif "ISO dates" in texto:
            salida = '{"reasoning":"r","percentiles":{"5":"2027-01-02","10":"2027-01-03","25":"2027-01-05","50":"2027-01-08","75":"2027-01-12","90":"2027-01-20","95":"2027-01-25"}}'
        elif modelo == "gemini-4-hydrogen":
            salida = "no pude"  # respuesta inservible: debe pasar a otro modelo
        else:
            salida = '{"reasoning":"r","percentiles":{"5":2,"10":3,"25":4,"50":5,"75":6,"90":7,"95":8}}'
        return Resp({"candidates": [{"content": {"parts": [{"text": "pensando", "thought": True}, {"text": salida}]}}]})

    def suelto(url, **k):
        estado["paginas"].append(url)
        if "gdelt" in url:
            return Resp({"articles": [{"url": f"https://medio{i % 3}.org/n{i}", "domain": f"medio{i % 3}.org", "title": f"Nota {i}", "seendate": "20261226T000000Z"} for i in range(6)]})
        if "//medio" in url:
            return Resp(texto="<nav>Menú</nav>" + "<p>" + "La nota completa trae el dato que hacía falta. " * 10 + "</p><p>corto</p>", tipo="text/html")
        if "fred.stlouisfed" in url:
            return Resp(texto="observation_date,DGS10\n" + "\n".join(f"{bot.datetime(2026, 1, 1) + bot.timedelta(days=i):%Y-%m-%d},{4 + (i % 7) / 100}" for i in range(300)) + "\n2026-12-25,.\n", tipo="application/csv")
        if "fiscaldata" in url:
            return Resp({"data": [{"auction_date": "2026-12-23", "high_discnt_rate": "3.6"}, {"auction_date": "2026-12-30", "high_discnt_rate": "null"}]})
        if "Current" in url:
            return Resp({"query": {"pages": [
                {"title": "Portal:Current events/2026 December 26", "revisions": [{"slots": {"main": {"content":
                    "*[[Acme|Acme Corp]] stock rises after '''record''' results, the largest in years. [https://x.org/a (X)]\n"
                    "*Otra cosa sin relación con el tema de hoy.\nAcme stock sin viñeta"}}}]},
                {"title": "Portal:Current events/2026 December 25", "missing": True}]}})
        if "wikipedia" in url:
            return Resp({"query": {"pages": {"1": {"extract": "Acme es una empresa."}}}})
        return Resp(texto="<html><script>x()</script><b>Dato: 42</b></html>", tipo="text/html")

    monkeypatch.setattr(bot.requests.Session, "request", metaculus)
    monkeypatch.setattr(bot.requests.Session, "get", gemini_get)
    monkeypatch.setattr(bot.requests.Session, "post", gemini_post)
    monkeypatch.setattr(bot.requests, "get", suelto)
    monkeypatch.setattr(bot.time, "sleep", lambda s: None)
    monkeypatch.setenv("METACULUS_TOKEN", "x")
    monkeypatch.setenv("GEMINI_API_KEY", "y")
    monkeypatch.setattr(bot, "TORNEOS", ["minibench"])
    return estado


def test_recorrido_completo(mundo, capsys):
    assert bot.main() == 0
    por_id = {p["question"]: p for p in mundo["pronosticos"]}
    assert sorted(por_id) == [1, 2, 3, 4, 5, 7] and len(mundo["pronosticos"]) == 6
    assert por_id[1]["probability_yes"] == 0.7
    assert abs(sum(por_id[2]["probability_yes_per_category"].values()) - 1) < 1e-6
    assert len(por_id[3]["continuous_cdf"]) == 201 and len(por_id[4]["continuous_cdf"]) == 12
    revisar_cdf(pregunta(arriba=True), por_id[3]["continuous_cdf"])
    revisar_cdf(pregunta(n=11), por_id[4]["continuous_cdf"])
    revisar_cdf(pregunta(arriba=True), por_id[5]["continuous_cdf"])
    assert abs(por_id[3]["continuous_cdf"][10] - 0.5) < 0.03   # la mediana de los modelos es 5 de 100
    assert len(mundo["comentarios"]) == 6 and all(c["is_private"] for c in mundo["comentarios"])
    assert "gemini-3.8-flash-image" not in mundo["modelos"] and mundo["modelos"].count("gemini-3.6-flash") == 1
    assert not any("rm" in u for u in mundo["paginas"] if "fred" in u) and any("id=DGS10&" in u for u in mundo["paginas"])
    comentario = next(c["text"] for c in mundo["comentarios"] if c["on_post"] == 101)
    assert "US Treasury auction high rate 4-Week, latest values: 2026-12-23: 3.6." in comentario
    pantalla = capsys.readouterr().out
    assert "0.7" not in pantalla and "SECRETO" not in pantalla


def test_si_un_modelo_no_contesta_sigue_con_los_demas(mundo, monkeypatch, capsys):
    normal, intentos = bot.requests.Session.post, []

    def lento(self, url, json=None, timeout=None):
        if "gemini-4-hydrogen" in url or ("tools" in json and "gemma-4-31b-it" in url):
            intentos.append(url)
            raise bot.requests.exceptions.ReadTimeout("tarde")
        assert timeout[1] <= bot.SEG_LLAMADA
        return normal(self, url, json=json, timeout=timeout)

    monkeypatch.setattr(bot.requests.Session, "post", lento)
    assert bot.main() == 0 and len(mundo["pronosticos"]) == 6
    # al que vota se le dan dos oportunidades por vuelta; el de búsqueda alterna con el otro y no se descarta
    assert sum("hydrogen" in u for u in intentos) == 2
    assert "no contestó (ReadTimeout)" in capsys.readouterr().out


def test_si_nadie_contesta_termina_y_avisa(mundo, monkeypatch, capsys):
    def nunca(self, url, json=None, timeout=None):
        raise bot.requests.exceptions.ConnectTimeout("tarde")

    monkeypatch.setattr(bot.requests.Session, "post", nunca)
    bot.main()
    assert "ningún modelo contestó" in capsys.readouterr().out and mundo["pronosticos"] == []


def test_una_pregunta_trabada_no_frena_a_las_demas(mundo, monkeypatch, capsys):
    normal = bot.investigar

    def trabada(g, q):
        while q["id"] == 1:
            pass
        return normal(g, q)

    monkeypatch.setattr(bot, "investigar", trabada)
    monkeypatch.setattr(bot, "SEG_PREGUNTA", 1)
    assert bot.main() == 0
    assert sorted(p["question"] for p in mundo["pronosticos"]) == [2, 3, 4, 5, 7]
    assert "Pregunta 1 (binary): no se envió (Demora" in capsys.readouterr().out


def test_sin_tiempo_no_llama():
    g = bot.Gemini.__new__(bot.Gemini)
    g.agotados, g.tropiezos, g.ultima, g.tope = set(), bot.Counter(), {}, bot.time.time() + 5
    with pytest.raises(RuntimeError, match="sin tiempo"):
        g.generar("gemini-x", "hola")


def test_paginas_mal_cerradas_no_atoran():
    inicio = bot.time.time()
    assert bot.limpiar_html("<nav>Menú</nav><p>Hola</p><script>x()</script><svg><b>no</b></svg> fin &amp; ya") == "Hola fin & ya"
    bot.limpiar_html("<svg " * 200_000)
    bot.limpiar_html("<script>a</script>" * 60_000)
    bot.limpiar_html("<" * 1_000_000)
    assert bot.time.time() - inicio < 5


def test_sucesos_relacionados(mundo):
    t = bot.sucesos(["What will be the closing price of Acme stock?"])
    assert t == "- 2026 December 26: Acme Corp stock rises after record results, the largest in years. (X)"
    assert bot.sucesos(["Nada que ver"]) == ""


def test_espera_si_no_hay_busqueda_y_queda_tiempo(mundo, monkeypatch, capsys):
    normal, original = bot.requests.Session.post, bot.preguntas_de

    def sin_busqueda(self, url, json=None, timeout=None):
        return Resp({"error": {}}, 503) if "tools" in json else normal(self, url, json=json, timeout=timeout)

    monkeypatch.setattr(bot.requests.Session, "post", sin_busqueda)
    for minutos, enviadas in ((170, 0), (60, 6)):
        cierre = (bot.datetime.now(bot.timezone.utc) + bot.timedelta(minutes=minutos)).isoformat()
        monkeypatch.setattr(bot, "preguntas_de", lambda post: [{**q, "cierra": cierre} for q in original(post)])
        mundo["pronosticos"].clear()
        assert bot.main() == 0 and len(mundo["pronosticos"]) == enviadas
    assert "queda para la siguiente vuelta" in capsys.readouterr().out


def test_tavily_es_opcional(mundo, monkeypatch, capsys):
    llamadas = []

    def publicar(url, **k):
        llamadas.append((url, k["headers"]["Authorization"], k["json"]["query"]))
        return Resp({"results": [{"url": "https://medio.org/a", "title": "Nota", "content": "DATO-TAVILY", "published_date": "2026-12-27"}]})

    monkeypatch.setattr(bot.requests, "post", publicar)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    assert bot.tavily(["x"]) == "" and llamadas == []
    monkeypatch.setenv("TAVILY_API_KEY", "clave-secreta")
    assert bot.main() == 0 and len(mundo["pronosticos"]) == 6
    assert "DATO-TAVILY" in mundo["comentarios"][0]["text"] and len(llamadas) == 12
    pantalla = capsys.readouterr().out
    assert "clave-secreta" not in pantalla and "DATO-TAVILY" not in pantalla
    monkeypatch.setattr(bot.requests, "post", lambda url, **k: Resp({}, 432))
    assert bot.tavily(["x", "y"]) == "" and "Tavily: HTTP 432" in capsys.readouterr().out


def test_articulos_uno_por_medio(mundo):
    t = bot.articulos(["precio de acme", "otra consulta", "tercera"])
    assert t.count("La nota completa") >= 3 and [t.count(f"[medio{i}.org") for i in range(3)] == [1, 1, 1] and "Menú" not in t and "corto" not in t


def test_la_fuente_de_wikipedia_se_lee_por_su_api(mundo):
    q = pregunta(criterios="Según https://en.wikipedia.org/wiki/Acme_Corp y https://ejemplo.org/x.")
    t = bot.pagina_fuente(q)
    assert "Acme es una empresa." in t and "Dato: 42" in t and any("titles=Acme_Corp" in u for u in mundo["paginas"])


def test_descargas_con_tope(monkeypatch):
    class Eterna(Resp):
        def iter_content(self, n):
            while True:
                yield b"x" * n
    monkeypatch.setattr(bot.requests, "get", lambda url, **k: Eterna(texto="", tipo="text/html"))
    assert len(bot.bajar("https://ejemplo.org", tope=200_000)[0]) < 300_000
    monkeypatch.setattr(bot.requests, "get", lambda url, **k: Eterna(texto="", tipo="application/pdf"))
    assert bot.bajar("https://ejemplo.org")[0] == ""


def test_el_motivo_no_filtra_el_proyecto():
    r = Resp({"error": {"status": "RESOURCE_EXHAUSTED", "message": "project 123456789", "details": [
        {"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier", "quotaValue": "20"}]}]}}, 429)
    assert bot.motivo(r) == "GenerateRequestsPerDayPerProjectPerModel-FreeTier=20"
    assert "123456789" not in bot.motivo(Resp({"error": {"status": "PERMISSION_DENIED", "message": "project 123456789"}}, 403))


def test_diagnostico(mundo, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["bot.py", "--diagnostico"])
    assert bot.diagnostico() == 0 and mundo["modelos"] == [] and "FRED: bien (300)" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["bot.py", "--diagnostico", "modelos"])
    assert bot.diagnostico() == 0
    pantalla = capsys.readouterr().out
    assert "voto gemini-3.8-flash: bien" in pantalla and "voto gemini-3.6-flash: cuota agotada" in pantalla
    assert "FRED: bien (300)" in pantalla and "SECRETO" not in pantalla


def test_retirar_y_excluir(mundo, monkeypatch):
    monkeypatch.setenv("RETIRAR", "12, 34")
    assert bot.main() == 0
    assert mundo["retirados"] == [{"question": 12}, {"question": 34}] and mundo["pronosticos"] == []
    monkeypatch.setenv("RETIRAR", "")
    monkeypatch.setattr(bot, "EXCLUIDAS", {1, 2})
    assert bot.main() == 0 and sorted(p["question"] for p in mundo["pronosticos"]) == [3, 4, 5, 7]


def test_mostrar_solo_en_practica(mundo, monkeypatch, capsys):
    monkeypatch.setenv("MOSTRAR", "true")
    assert bot.main() == 0 and "SECRETO" not in capsys.readouterr().out
    monkeypatch.setattr(bot, "TORNEOS", ["bot-testing-area", "minibench"])
    assert bot.main() == 0 and "SECRETO" not in capsys.readouterr().out
    monkeypatch.setattr(bot, "TORNEOS", ["bot-testing-area"])
    assert bot.main() == 0 and "SECRETO" in capsys.readouterr().out


def test_sin_fuentes_no_se_usa_la_busqueda(mundo, monkeypatch, capsys):
    normal = bot.requests.Session.post

    def inventa(self, url, json=None, timeout=None):
        if "tools" in json:
            return Resp({"candidates": [{"content": {"parts": [{"text": "INVENTADO"}]}}]})
        return normal(self, url, json=json, timeout=timeout)

    monkeypatch.setattr(bot.requests.Session, "post", inventa)
    assert bot.main() == 0
    assert "contestó sin buscar" in capsys.readouterr().out
    assert not any("INVENTADO" in c["text"] for c in mundo["comentarios"])


def test_la_cuota_de_busqueda_no_quita_el_voto():
    g = bot.Gemini.__new__(bot.Gemini)
    g.disponibles, g.agotados = ["gemma-4-31b-it"], {"gemma-4-31b-it+web"}
    assert g.elegir(bot.MODELOS_BUSQUEDA, 3, buscar=True) == [] and g.elegir([r"gemma-4-31b-it"], 1) == ["gemma-4-31b-it"]


def test_resumen_de_serie():
    dias = [bot.datetime(2026, 1, 1, tzinfo=bot.timezone.utc) + bot.timedelta(days=7 * i) for i in range(52)]
    serie = [(f"{d:%Y-%m-%d}", 3.5 + 0.01 * (i % 2)) for i, d in enumerate(dias)]
    t = bot.resumen_serie("X", serie, dias[-1] + bot.timedelta(days=15))
    assert "Past change over 2 observations" in t and "50th percentile +0," in t
    assert "Past change" not in bot.resumen_serie("X", serie[:10], dias[-1])


def test_lee_json_mal_formado():
    assert bot.leer_json('Va:\n```json\n{"reasoning": "sube a \\$5\nmañana", "probability": 0.4}\n```')["probability"] == 0.4
    for malo in ("nada", "{roto", "{'a': 1}"):
        with pytest.raises(bot.Inservible):
            bot.leer_json(malo)


def test_filtra_lo_que_propone_el_modelo():
    assert bot.filtrar(["DGS10", "a b", None, "DGS10", 5, "X" * 99], r"[A-Z0-9_]{2,30}", 3) == ["DGS10"]
    assert bot.filtrar("4-Week", r"\d{1,2}-(Day|Week|Year)", 1) == ["4-Week"]
    assert bot.filtrar("", r".+", 1) == [] and bot.filtrar(None, r".+", 1) == []


def test_sin_llaves_avisa(monkeypatch, capsys):
    monkeypatch.delenv("METACULUS_TOKEN", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert bot.main() == 1 and "Faltan secretos" in capsys.readouterr().out
