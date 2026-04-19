## Titulo do Bloco
Objetivo: gerenciar empresas/tenants e planos do SaaS.
Entradas: nome, slug, CNPJ e plano.
Saidas: empresa criada e associada ao usuario.
Efeitos colaterais: grava organizations e memberships.
Como testar: criar empresa pelo painel admin.
Onde corrigir: `modules/organizations/service.py`.
