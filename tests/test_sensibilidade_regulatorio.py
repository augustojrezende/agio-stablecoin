"""Adendo 3: a lista ampliada só acrescenta normas e não mexe na congelada."""
import importlib.util
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("sens", RAIZ / "scripts" / "sensibilidade_regulatorio.py")
sens = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sens)


def _congelada():
    return pd.DataFrame([
        {"data": "2026-09-21", "tipo": "fiscal", "descricao": "Relatório bimestral", "data_anuncio": "2026-09-21",
         "agendado": "sim", "fonte": "x", "sobreposto": "nao"},
        {"data": "2026-06-01", "tipo": "externo", "descricao": "Choque", "data_anuncio": "2026-06-01",
         "agendado": "nao", "fonte": "y", "sobreposto": "nao"},
    ])


def test_acrescenta_so_as_normas_do_adendo():
    cal = pd.bdate_range("2026-01-02", "2026-10-30")
    amp = sens.lista_com_extras(_congelada(), cal)
    assert len(amp) == 2 + len(sens.EXTRAS)
    assert set(amp["descricao"]) >= {"Relatório bimestral", "Choque"}
    assert (amp.loc[~amp["descricao"].isin(["Relatório bimestral", "Choque"]), "tipo"] == "regulatorio").all()


def test_norma_perto_de_evento_fiscal_o_torna_sobreposto():
    cal = pd.bdate_range("2026-01-02", "2026-10-30")
    amp = sens.lista_com_extras(_congelada(), cal).set_index("descricao")
    assert amp.loc["Relatório bimestral", "sobreposto"] == "sim"   # 23/09 cai na janela de 21/09
    assert amp.loc["Choque", "sobreposto"] == "nao"


def test_nao_usa_dados_depois_da_descoberta():
    assert sens.FIM_DESCOBERTA.isoformat() == "2026-10-31"
