"""
Testa a busca de leads no Google pelo terminal.
NÃO salva os leads no banco (no sistema, só os favoritos são salvos).
Atenção: os leads mostrados entram em leads_vistos (só o place_id) e ficam
escondidos das buscas da tela por 48 horas, como numa busca normal.

Como rodar (com o ambiente virtual ativo):
    python testar_busca.py
"""

import sys

from src import instagram
from src.busca_leads import LIMITE_MAXIMO_LEADS, ErroBusca, buscar_leads, limpar_entrada
from src.score import rotulo_score

NICHO = "barbearia"

# Campos que vêm do Google -> nome amigável
CAMPOS_GOOGLE = {
    "nome": "Nome",
    "endereco": "Endereço",
    "telefone": "Telefone",
    "website": "Site",
    "nota_google": "Nota no Google",
    "total_avaliacoes": "Nº de avaliações",
    "link_google_maps": "Link do Google Maps",
}


def cortar(texto, tamanho: int) -> str:
    """Encurta o texto para caber na coluna da tabela."""
    texto = "-" if texto is None else str(texto)
    return texto if len(texto) <= tamanho else texto[: tamanho - 1] + "…"


def mostrar_tabela(leads: list[dict]) -> None:
    colunas = [
        ("Score", "score_oportunidade", 6),
        ("Nome", "nome", 30),
        ("Telefone", "telefone", 16),
        ("Site?", "tem_site", 5),
        ("Instagram", "instagram", 22),
        ("Nota", "nota_google", 4),
        ("Aval.", "total_avaliacoes", 6),
    ]
    cabecalho = " | ".join(t.ljust(w) for t, _, w in colunas)
    print(cabecalho)
    print("-" * len(cabecalho))
    for lead in leads:
        linha = []
        for _, campo, largura in colunas:
            valor = lead.get(campo)
            if campo == "tem_site":
                valor = "sim" if valor else "não"
            elif campo == "score_oportunidade":
                valor = rotulo_score(valor)
            elif campo == "instagram" and valor:
                valor = f"@{valor} ({lead.get('instagram_origem')})"
            linha.append(cortar(valor, largura).ljust(largura))
        print(" | ".join(linha))


def mostrar_campos(leads: list[dict]) -> None:
    total = len(leads)
    for campo, nome in CAMPOS_GOOGLE.items():
        preenchidos = sum(1 for l in leads if l.get(campo) is not None)
        if preenchidos == total:
            situacao = "OK - veio em todos"
        elif preenchidos == 0:
            situacao = "VAZIO em todos (provavelmente não liberado)"
        else:
            situacao = "veio em alguns (normal: nem todo negócio tem)"
        print(f"  {nome.ljust(20)} {preenchidos:>2}/{total}  {situacao}")


def main() -> int:
    print("=" * 60)
    print(f" Teste de busca: {NICHO}")
    print("=" * 60)

    cidade = limpar_entrada(input("\nDigite a cidade (ex: Curitiba): "))
    uf = limpar_entrada(input("Digite a UF (ex: PR): ")).upper()
    if not cidade or not uf:
        print("[ERRO] Você precisa digitar a cidade e a UF.")
        return 1

    print(f"\nBuscando '{NICHO} em {cidade} - {uf}' no Google ({LIMITE_MAXIMO_LEADS} resultados)...")

    try:
        resumo = buscar_leads(NICHO, cidade, uf, LIMITE_MAXIMO_LEADS)
    except ErroBusca as erro:
        print(f"\n[ERRO] {erro}")
        return 1

    leads = resumo["leads"]

    print("\n--- RESUMO ---")
    print(f"  Busca feita:              {resumo['busca']}")
    print(f"  Pedidos:                  {resumo['pedidos']}")
    print(f"  Olhados no Google:        {resumo['encontrados']}")
    print(f"  Ocultos (vistos 48h):     {resumo['ocultados_vistos']}")
    print(f"  Ocultos (já salvos):      {resumo['ocultados_salvos']}")
    print(f"  Páginas do Google usadas: {resumo['paginas_google']}")
    print(f"  Novos para avaliar:       {resumo['novos']}")
    for aviso in resumo.get("avisos") or []:
        print(f"  [AVISO] {aviso}")
    print(f"  {instagram.texto_resumo(resumo['instagram'])}")
    for aviso in instagram.avisos_do_resumo(resumo["instagram"]):
        print(f"  [AVISO] {aviso}")

    if not leads:
        print("\nNenhum resultado novo. Tente outra cidade ou outro nicho.")
        return 0

    print("\n--- 5 PRIMEIROS RESULTADOS ---")
    mostrar_tabela(leads[:5])

    print("\n--- O QUE A SUA CHAVE ESTÁ LIBERANDO ---")
    mostrar_campos(leads)
    print("\n[OK] Teste concluído. Nada foi salvo: para favoritar, use a tela (streamlit run app.py).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
