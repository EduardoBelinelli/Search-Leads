"""
Modelos da primeira mensagem de WhatsApp (tela Mensagens).

São dois modelos: um para quem JÁ tem site e outro para quem NÃO tem
(ou só tem rede social). Você pode usar estes campos no texto, que são
trocados pelos dados do lead na hora:
    {nome}    nome do negócio
    {cidade}  cidade do lead
    {nicho}   nicho da busca (ex: barbearia)

Os modelos ficam salvos no arquivo mensagens.json, na pasta do projeto
(não vão para o banco). Sem o arquivo, valem os modelos padrão abaixo.
"""

import json
from pathlib import Path

from src.score import e_rede_social

ARQUIVO = Path(__file__).resolve().parent.parent / "mensagens.json"

CAMPOS = ("nome", "cidade", "nicho")

PADRAO = {
    "sem_site": (
        "Olá! Tudo bem? Vi o perfil de {nome} no Google Maps e notei que vocês ainda não "
        "têm um site. Eu crio sites profissionais para pequenos negócios, que ajudam a ser "
        "encontrado no Google e a atrair mais clientes. Posso te mostrar uma ideia de como "
        "ficaria, sem compromisso?"
    ),
    "com_site": (
        "Olá! Tudo bem? Vi o perfil de {nome} no Google Maps e vi que vocês já têm um site. "
        "Trabalho com criação de sites para pequenos negócios e tenho algumas ideias para "
        "deixá-lo mais moderno e trazer mais clientes pelo Google. Posso te mostrar uma ideia "
        "de como ficaria, sem compromisso?"
    ),
}


def carregar() -> dict:
    """Os modelos salvos (ou os padrão, se não houver arquivo ou ele estiver estragado)."""
    try:
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dict(PADRAO)
    return {chave: str(dados.get(chave) or PADRAO[chave]) for chave in PADRAO}


def salvar(modelos: dict) -> None:
    """Grava os modelos no arquivo mensagens.json."""
    limpos = {chave: (modelos.get(chave) or "").strip() or PADRAO[chave] for chave in PADRAO}
    ARQUIVO.write_text(json.dumps(limpos, ensure_ascii=False, indent=2), encoding="utf-8")


def restaurar_padrao() -> None:
    """Apaga os modelos salvos: volta a valer o texto padrão."""
    try:
        ARQUIVO.unlink()
    except FileNotFoundError:
        pass


def preencher(modelo: str, lead: dict) -> str:
    """Troca {nome}, {cidade} e {nicho} pelos dados do lead (o resto fica igual)."""
    valores = {
        "nome": lead.get("nome") or "vocês",
        "cidade": lead.get("cidade") or "sua cidade",
        "nicho": lead.get("nicho") or "seu negócio",
    }
    texto = modelo
    for campo, valor in valores.items():
        texto = texto.replace("{" + campo + "}", str(valor))
    return texto


def tipo_do_lead(lead: dict) -> str:
    """'com_site' se o lead tem um site de verdade; senão 'sem_site'."""
    tem_site = lead.get("tem_site") and not e_rede_social(lead.get("website"))
    return "com_site" if tem_site else "sem_site"


def montar(lead: dict, modelos: dict | None = None) -> str:
    """A mensagem pronta para este lead, usando o modelo certo."""
    modelos = modelos or carregar()
    return preencher(modelos[tipo_do_lead(lead)], lead)
