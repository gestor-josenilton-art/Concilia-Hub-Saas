## Titulo do Bloco
Objetivo: administrar usuarios e acessos do SaaS.
Entradas: nome, email, senha, perfil e tenant.
Saidas: usuarios criados e memberships atualizados.
Efeitos colaterais: grava usuarios e permissoes no banco.
Como testar: criar usuario administrador e operador no painel.
Onde corrigir: `modules/users/service.py`.
