"""
Testa se a conexão com o Supabase está funcionando.

Como rodar (com o ambiente virtual ativo):
    python testar_conexao.py
"""

import os
import sys

from src import database


def status_variavel(nome: str) -> str:
    # Mostra só se está preenchida ou não. NUNCA mostra o valor.
    return "preenchida" if (os.getenv(nome) or "").strip() else "FALTANDO"


def main() -> int:
    print("=" * 55)
    print(" Teste de conexão com o Supabase")
    print("=" * 55)

    # 1) Verifica o arquivo .env
    if not (database.PASTA_PROJETO / ".env").exists():
        print("\n[ERRO] Arquivo .env não encontrado.")
        print("  Copie o arquivo .env.example, renomeie para .env")
        print("  e preencha suas chaves.")
        return 1

    print("\nVariáveis do .env:")
    for nome in ("SUPABASE_URL", "SUPABASE_KEY", "GOOGLE_PLACES_API_KEY"):
        print(f"  - {nome}: {status_variavel(nome)}")

    # 2) Verifica o tipo da chave (sem mostrar o valor)
    tipo = database.tipo_da_chave()
    if tipo == "publica":
        print("\n[ATENÇÃO] Sua SUPABASE_KEY parece ser a chave PÚBLICA")
        print("  (anon / publishable). Com o RLS ligado ela não consegue")
        print("  ler nem gravar leads. Use a chave SECRETA")
        print("  (secret / service_role).")

    # 3) Tenta conectar e consultar a tabela
    try:
        total = database.contar_leads()
    except database.ErroConfiguracao as erro:
        print(f"\n[ERRO] {erro}")
        return 1
    except Exception as erro:  # noqa: BLE001
        texto = str(erro)
        print("\n[ERRO] Não foi possível consultar o Supabase.")
        if "PGRST205" in texto or "42P01" in texto or "does not exist" in texto:
            print("  A conexão funcionou, mas a tabela 'leads' não existe.")
            print("  Execute o arquivo sql/criar_tabelas.sql no SQL Editor")
            print("  do Supabase (veja o README.md).")
        elif "Invalid API key" in texto or "401" in texto:
            print("  A chave SUPABASE_KEY parece estar errada.")
        elif "permission denied" in texto or "42501" in texto:
            print("  Permissão negada. Confira se está usando a chave SECRETA.")
        else:
            print("  Confira se a SUPABASE_URL está correta e se você está")
            print("  conectado à internet.")
            print(f"  Detalhe técnico: {type(erro).__name__}")
        return 1

    print("\n[OK] Conexão com o Supabase funcionando!")
    print(f"  A tabela 'leads' tem {total} lead(s) cadastrado(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
