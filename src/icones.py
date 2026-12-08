"""
Dicionário central de ícones do sistema (Material Symbols, do Google).

Para trocar um ícone em TODAS as telas, mude só o valor aqui.
Lista de nomes: https://fonts.google.com/icons (use o nome em minúsculas,
com "_" no lugar dos espaços, ex: "photo_camera").

Dois jeitos de usar:
    - em parâmetros do Streamlit (icon= de st.button, st.page_link,
      st.expander, st.toast, st.error...): ICONES["favoritar"]
      -> ":material/star:"
    - dentro do HTML que montamos (cards, linhas, linha do tempo):
      html("favoritar") -> <span class="ic">star</span>
      (a classe .ic, em src/estilo.py, usa a fonte de ícones que o
      próprio Streamlit já carrega).

Regra: a mesma ação usa SEMPRE o mesmo ícone, em todas as telas.
"""

import html as _html

ICONES = {
    # Sistema e menu lateral
    "sistema": ":material/radar:",
    "grupo_prospeccao": ":material/travel_explore:",
    "inicio": ":material/home:",
    "meus_leads": ":material/star:",
    "referencias": ":material/bookmark:",
    "grupo_analise": ":material/monitoring:",
    "dashboard": ":material/dashboard:",
    "grupo_configuracoes": ":material/settings:",
    "mensagens": ":material/mail:",
    "configuracoes": ":material/tune:",

    # Ações sobre um lead
    "favoritar": ":material/star:",
    "referencia": ":material/bookmark:",
    "dispensar": ":material/close:",
    "buscar": ":material/search:",
    "whatsapp": ":material/chat:",
    "telefone": ":material/call:",
    "anterior": ":material/chevron_left:",
    "proxima": ":material/chevron_right:",
    "site": ":material/language:",
    "sem_site": ":material/web_asset_off:",
    "instagram": ":material/photo_camera:",
    "maps": ":material/location_on:",
    "reprocessar": ":material/refresh:",
    "backup": ":material/backup:",
    "remover": ":material/delete:",
    "remover_instagram": ":material/link_off:",
    "sugestao": ":material/lightbulb:",
    "confirmado": ":material/verified:",
    "exportar": ":material/download:",
    "salvar": ":material/save:",
    "abrir": ":material/open_in_new:",
    "link_externo": ":material/arrow_outward:",
    "revisar": ":material/fact_check:",
    "correto": ":material/check_circle:",
    "errado": ":material/cancel:",
    "esquecer": ":material/history:",
    "limpar": ":material/delete_sweep:",
    "restaurar": ":material/restart_alt:",

    # Origem do Instagram
    "origem_google": ":material/location_on:",
    "origem_site": ":material/language:",
    "origem_busca": ":material/manage_search:",
    "origem_confirmado": ":material/verified:",

    # Estados e avisos
    "pendente": ":material/schedule:",
    "nao_encontrado": ":material/search_off:",
    "sucesso": ":material/check_circle:",
    "aviso": ":material/warning:",
    "erro": ":material/error:",
    "info": ":material/info:",
    "banco": ":material/database:",
    "seta": ":material/chevron_right:",

    # Temperatura do score e números
    "quente": ":material/local_fire_department:",
    "morno": ":material/thermostat:",
    "frio": ":material/ac_unit:",
    "nota": ":material/star_rate:",
    "favoritos": ":material/star:",
    "contatados": ":material/chat:",
    "em_conversa": ":material/forum:",
    "fechados": ":material/handshake:",
}


def nome(chave: str) -> str:
    """'favoritar' -> 'star' (o nome puro do ícone, sem ':material/')."""
    valor = ICONES.get(chave, chave)
    return valor.removeprefix(":material/").removesuffix(":")


def html(chave: str, classe: str = "", titulo: str = "") -> str:
    """Ícone para usar dentro de HTML: <span class="ic">star</span>."""
    extra = f" {classe}" if classe else ""
    dica = f' title="{_html.escape(titulo, quote=True)}"' if titulo else ' aria-hidden="true"'
    return f'<span class="ic{extra}"{dica}>{nome(chave)}</span>'
