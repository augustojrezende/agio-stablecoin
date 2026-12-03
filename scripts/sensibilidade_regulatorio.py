"""Análise de sensibilidade do adendo 3: eventos regulatórios na descoberta.

A lista da descoberta (`dados/manual/eventos.csv`, tag `congelamento-v2`)
não muda. Este script monta, só em memória, a mesma lista com as normas do
BC que passam no critério regulatório do adendo 3 e não estavam nela, marca
de novo as sobreposições e roda o mesmo estudo de evento de `agio testar`
**só com dados da descoberta** (até 30/10/2026). Compara as duas listas.

Uso (no Mac, com os dados):
    python scripts/sensibilidade_regulatorio.py

Grava `dados/resultados/sensibilidade_regulatorio.csv` e imprime a tabela.
Não lê nenhum dado da validação: a base é cortada antes de 31/10/2026.
"""
from __future__ import annotations

import importlib.util
from datetime import date
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
FIM_DESCOBERTA = date(2026, 10, 31)  # exclusivo: dados até 30/10/2026

# Normas que passam no critério do adendo 3 e não estão na lista congelada.
# (data_anuncio, depois_da_janela, tipo, descrição, fonte, agendado)
# Hora de publicação desconhecida: o evento conta no próprio dia (regra do adendo 3).
EXTRAS = [
    ("2026-04-30", False, "regulatorio",
     "Res. BCB 561 proíbe ativos virtuais, inclusive stablecoins, na liquidação do eFX",
     "https://www.theblock.co/news/macro/2026-05-01-brazil-central-bank-prohibits-crypto-use-in-regulated-cross-border-payments-under-new-fx-rules-399713",
     False),
    ("2026-09-23", False, "regulatorio",
     "Res. BCB 589: vedação a operar com prestadoras não autorizadas e prazo de encerramento",
     "https://tiinside.com.br/23/09/2026/bc-aprimora-regras-relativas-a-prestacao-de-servicos-de-ativos-virtuais/",
     False),
    ("2026-10-01", False, "regulatorio",
     "Vigência da Res. BCB 561 (eFX) e das regras de contrapartes da Res. BCB 589",
     "https://tiinside.com.br/23/09/2026/bc-aprimora-regras-relativas-a-prestacao-de-servicos-de-ativos-virtuais/",
     True),
]


def _montar_eventos_mod():
    spec = importlib.util.spec_from_file_location("montar_eventos", RAIZ / "scripts" / "montar_eventos.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def lista_com_extras(congelada: pd.DataFrame, calendario) -> pd.DataFrame:
    """Lista congelada + EXTRAS, com as sobreposições marcadas de novo."""
    me = _montar_eventos_mod()
    novas = pd.DataFrame([me._linha(date.fromisoformat(a), d, t, desc, f, ag)
                          for a, d, t, desc, f, ag in EXTRAS])
    base = congelada.drop(columns=["sobreposto"], errors="ignore").copy()
    for col in ("data", "data_anuncio"):
        base[col] = pd.to_datetime(base[col]).dt.date
    juntos = (pd.concat([base, novas], ignore_index=True)
              .sort_values(["data", "tipo"]).reset_index(drop=True))
    return me.marcar_sobreposicoes(juntos, calendario)


def resumir(nome: str, base: pd.DataFrame, eventos: pd.DataFrame) -> list[dict]:
    from agio.analise import estudo_evento

    linhas = []
    listas = [("completa", eventos), ("sem_sobrepostos", eventos[eventos["sobreposto"] == "nao"])]
    for lista_nome, lista in listas:
        for coluna in ["agio_anormal", "agio_ajustado_dolar", "negocios_anormal"]:
            _, grupos, comp = estudo_evento(base, lista, coluna)
            todos = grupos[grupos["tipo"] == "todos"].iloc[0]
            linha = {"versao": nome, "lista": lista_nome, "coluna": coluna,
                     "n_eventos": int(todos["n"]), "car_todos": todos["car_medio"],
                     "p_todos": todos["p_valor_permutacao"]}
            if comp:
                linha.update({"n_dom": comp["n_domesticos"], "n_ext": comp["n_externos"],
                              "dom_menos_ext": comp["diferenca"],
                              "p_dom_ext": comp["p_valor_permutacao"]})
            ext = grupos[grupos["tipo"] == "externo"]
            if len(ext):
                linha.update({"car_externos": ext.iloc[0]["car_medio"],
                              "p_externos": ext.iloc[0]["p_valor_permutacao"]})
            linhas.append(linha)
    return linhas


def main() -> None:
    from agio import armazenamento as arm
    from agio.analise import ajustar_pelo_dolar, montar_base, periodo

    def opcional(nome):
        try:
            return arm.ler_tratado(nome)
        except FileNotFoundError:
            return None

    base = montar_base(arm.ler_tratado("agio_diario"), arm.ler_tratado("painel_diario"),
                       arm.ler_tratado("ptax"), arm.ler_tratado("precos_usdt_brl"),
                       opcional("juro_real_10a"), opcional("vix"))
    base = periodo(base, None, FIM_DESCOBERTA).reset_index(drop=True)
    base["agio_ajustado_dolar"] = ajustar_pelo_dolar(base)

    congelada = pd.read_csv(RAIZ / "dados" / "manual" / "eventos.csv")
    congelada = congelada[pd.to_datetime(congelada["data"]) < pd.Timestamp(FIM_DESCOBERTA)]
    calendario = _montar_eventos_mod().calendario_ptax()
    ampliada = lista_com_extras(congelada, calendario)

    linhas = resumir("congelada", base, congelada) + resumir("com_normas_adendo3", base, ampliada)
    saida = pd.DataFrame(linhas)
    destino = RAIZ / "dados" / "resultados" / "sensibilidade_regulatorio.csv"
    destino.parent.mkdir(parents=True, exist_ok=True)
    saida.to_csv(destino, index=False)

    chave = lambda df: pd.to_datetime(df["data"]).dt.strftime("%Y-%m-%d") + "|" + df["descricao"]
    isolados_antes = set(chave(congelada[congelada["sobreposto"] == "nao"]))
    mudou = ampliada[(ampliada["sobreposto"] == "sim") & chave(ampliada).isin(isolados_antes)]
    pd.set_option("display.width", 200)
    print(f"Eventos: congelada {len(congelada)}, com normas {len(ampliada)}.")
    print(f"Isolados: congelada {(congelada['sobreposto'] == 'nao').sum()}, "
          f"com normas {(ampliada['sobreposto'] == 'nao').sum()}.")
    if len(mudou):
        print("Deixaram de ser isolados:")
        print(mudou[["data", "tipo", "descricao"]].to_string(index=False))
    print(saida.round(4).to_string(index=False))
    print(f"\nSalvo em {destino}")


if __name__ == "__main__":
    main()
