from __future__ import annotations

import html
import re
from functools import lru_cache
from email.parser import BytesParser
from email.policy import default
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

from auth.security import compute_session_expiry, generate_session_token, hash_password, verify_password
from config.settings import settings
from database.db import (
    count_users,
    create_initial_admin,
    create_session,
    delete_session,
    get_session,
    get_user_by_email,
    list_user_organizations,
    switch_session_organization,
    user_has_organization,
)
from modules.counterparties.service import criar_contraparte, diagnostico_contrapartes, listar_contrapartes
from modules.ledger.service import criar_lancamento_manual, diagnostico_razao, importar_razao, listar_lancamentos
from modules.organizations.service import criar_empresa, diagnostico_empresas, listar_empresas
from modules.reconciliation.service import (
    diagnostico_conciliacao,
    executar_conciliacao,
    obter_ultimo_relatorio,
    registrar_conciliacao_manual,
)
from modules.statements.service import diagnostico_extratos, importar_extrato, listar_movimentos, listar_uploads, obter_ultimo_upload
from modules.users.service import criar_usuario, diagnostico_usuarios, listar_memberships, listar_usuarios

STATIC_FILE = settings.static_dir / 'style.css'


def safe(value: Any) -> str:
    return html.escape(str(value or ''))


def slugify(value: str) -> str:
    slug = re.sub(r'[^a-zA-Z0-9]+', '-', (value or '').strip().lower())
    return slug.strip('-') or 'empresa'


def format_currency(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return '-'
    text = f'{number:,.2f}'
    return 'R$ ' + text.replace(',', 'X').replace('.', ',').replace('X', '.')


def badge(text: str, style: str = 'info') -> str:
    return f'<span class="badge {style}">{safe(text)}</span>'


def redirect_message(message: str) -> str:
    return quote(message, safe='')


@lru_cache(maxsize=1)
def load_css() -> str:
    try:
        return STATIC_FILE.read_text(encoding='utf-8')
    except OSError:
        return ''


def page(title: str, body: str) -> str:
    return f'''<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{safe(title)}</title>
  <style>{load_css()}</style>
</head>
<body>{body}</body>
</html>'''


def notice(message: str | None) -> str:
    if not message:
        return ''
    return f'<div class="notice">{safe(message)}</div>'


def render_setup(message: str | None = None) -> str:
    return page(
        'Configurar Concilia Hub',
        f'''
        <main class="auth-shell">
          <section class="auth-card">
            <div class="hero-grid">
              <div>
                <div class="eyebrow">Bloco 1 · Orquestrador</div>
                <h1>Configurar o tenant administrador.</h1>
                <p class="muted">Esse primeiro bloco cria o administrador, a empresa inicial e habilita os modulos internos do mini ERP de conciliacao bancaria.</p>
                <ul class="helper-list">
                  <li>login com senha hasheada e sessao com expiracao</li>
                  <li>empresa isolada por tenant</li>
                  <li>modulos internos por usuario e permissao</li>
                </ul>
              </div>
              <div class="panel">
                <strong>Arquitetura ativa</strong>
                <p class="muted">usuarios -> empresas -> modulos -> extratos/livro razao -> conciliacao -> relatorios</p>
              </div>
            </div>
            {notice(message)}
            <form method="post" action="/setup" class="grid-3">
              <label>Nome do administrador<input name="full_name" required></label>
              <label>E-mail<input type="email" name="email" required></label>
              <label>Senha<input type="password" name="password" minlength="8" required></label>
              <label>Empresa inicial<input name="organization_name" required></label>
              <label>Slug da empresa<input name="organization_slug" required></label>
              <label>CNPJ da empresa<input name="tax_id"></label>
              <label>Plano
                <select name="plan">
                  <option value="basico">Basico</option>
                  <option value="profissional" selected>Profissional</option>
                </select>
              </label>
              <div></div>
              <div style="display:flex;align-items:end;"><button type="submit">Criar ambiente</button></div>
            </form>
          </section>
        </main>
        ''',
    )


def render_login(message: str | None = None) -> str:
    return page(
        'Entrar',
        f'''
        <main class="auth-shell">
          <section class="auth-card" style="max-width:560px;">
            <div>
              <div class="eyebrow">Acesso seguro</div>
              <h1>Entrar no Concilia Hub.</h1>
              <p class="muted">Use seu usuario para acessar apenas os tenants e modulos associados a voce.</p>
            </div>
            {notice(message)}
            <form method="post" action="/login" class="grid-2">
              <label>E-mail<input type="email" name="email" required></label>
              <label>Senha<input type="password" name="password" required></label>
              <div></div>
              <div style="display:flex;justify-content:flex-end;align-items:end;"><button type="submit">Entrar</button></div>
            </form>
          </section>
        </main>
        ''',
    )


def render_table(headers: list[str], rows: list[list[str]]) -> str:
    if not rows:
        return '<div class="empty"><strong>Sem dados.</strong></div>'
    thead = ''.join(f'<th>{safe(header)}</th>' for header in headers)
    tbody = ''.join('<tr>' + ''.join(f'<td>{cell}</td>' for cell in row) + '</tr>' for row in rows)
    return f'<div class="table-wrap"><table><thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table></div>'


def navigation(active: str, session: dict[str, Any]) -> str:
    entries = [
        ('dashboard', '/', 'Dashboard'),
        ('counterparties', '/counterparties', 'Clientes e Fornecedores'),
        ('ledger', '/ledger', 'Livro Razao'),
        ('statements', '/statements', 'Extratos'),
        ('reconciliation', '/reconciliation', 'Conciliacao'),
        ('reports', '/reports', 'Relatorios'),
        ('diagnostics', '/diagnostics', 'Diagnosticos'),
    ]
    allowed = set(session.get('allowed_modules', []))
    links = []
    for key, url, label in entries:
        if key not in allowed and not session.get('is_admin'):
            continue
        css = 'nav-link active' if key == active else 'nav-link'
        links.append(f'<a class="{css}" href="{url}">{safe(label)}</a>')
    if session.get('is_admin'):
        css = 'nav-link active' if active == 'users' else 'nav-link'
        links.insert(1, f'<a class="{css}" href="/users">Admin e Empresas</a>')
    return ''.join(links)


def private_shell(session: dict[str, Any], organizations: list[dict[str, Any]], active: str, content: str, message: str | None = None) -> str:
    options = ''.join(
        f'<option value="{org["id"]}" {"selected" if int(org["id"]) == int(session["organization_id"]) else ""}>{safe(org["name"])} ({safe(org["plan"])})</option>'
        for org in organizations
    )
    return page(
        settings.app_name,
        f'''
        <main class="layout">
          <header class="topbar">
            <div class="brand">
              <h1>{safe(settings.app_name)}</h1>
              <p>{safe(session['organization_name'])} · {safe(session['full_name'])} · {safe(session['role'])}</p>
            </div>
            <div class="inline-form">
              <form method="post" action="/switch-organization" class="inline-form">
                <select name="organization_id">{options}</select>
                <button type="submit" class="secondary">Trocar empresa</button>
              </form>
              <form method="post" action="/logout"><button type="submit" class="secondary">Sair</button></form>
            </div>
          </header>
          <div class="shell">
            <aside class="sidebar">{navigation(active, session)}</aside>
            <section class="content">{notice(message)}{content}</section>
          </div>
        </main>
        ''',
    )


def render_dashboard(session: dict[str, Any], organizations: list[dict[str, Any]], message: str | None = None) -> str:
    counterparties = listar_contrapartes(int(session['organization_id']))
    ledger_entries = listar_lancamentos(int(session['organization_id']))
    uploads = listar_uploads(int(session['organization_id']))
    report = obter_ultimo_relatorio(int(session['organization_id']))
    summary = report.get('summary', {}) if report else {}
    latest_upload = uploads[0] if uploads else None

    content = f'''
    <section class="metrics">
      <div class="metric"><span class="muted">Contrapartes</span><strong>{len(counterparties)}</strong><small class="muted">clientes e fornecedores do tenant</small></div>
      <div class="metric"><span class="muted">Livro razao</span><strong>{len(ledger_entries)}</strong><small class="muted">lancamentos carregados</small></div>
      <div class="metric"><span class="muted">Ultimo extrato</span><strong>{safe(latest_upload['record_count'] if latest_upload else 0)}</strong><small class="muted">movimentos importados</small></div>
      <div class="metric"><span class="muted">Cobertura</span><strong>{safe(summary.get('cobertura_percentual', 0))}%</strong><small class="muted">percentual conciliado</small></div>
    </section>
    <section class="split">
      <div class="panel">
        <div class="section-header"><h2>Fluxo operacional</h2>{badge('Multi-tenant', 'info')}</div>
        <ol class="helper-list">
          <li>cadastre clientes e fornecedores</li>
          <li>importe ou lance o livro razao</li>
          <li>anexe o extrato bancario CSV, OFX ou XLSX</li>
          <li>execute a conciliacao automatica</li>
          <li>analise conciliados e pendencias no relatorio</li>
        </ol>
      </div>
      <div class="panel">
        <div class="section-header"><h2>Ultima conciliacao</h2>{badge(report['created_at'] if report else 'sem execucao', 'ok' if report else 'warn')}</div>
        <p class="muted">Conciliados: {safe(summary.get('conciliado_count', 0))}</p>
        <p class="muted">Nao conciliados no extrato: {safe(summary.get('nao_conciliado_extrato_count', 0))}</p>
        <p class="muted">Nao conciliados no razao: {safe(summary.get('nao_conciliado_razao_count', 0))}</p>
        <p class="muted">Valor conciliado: {format_currency(summary.get('conciliado_amount', 0))}</p>
      </div>
    </section>
    '''
    return private_shell(session, organizations, 'dashboard', content, message)


def render_users(session: dict[str, Any], organizations: list[dict[str, Any]], message: str | None = None) -> str:
    all_users = listar_usuarios()
    all_orgs = listar_empresas()
    memberships = listar_memberships()
    user_rows = [
        [safe(user['full_name']), safe(user['email']), badge('admin' if user['is_admin'] else 'operador', 'ok' if user['is_admin'] else 'info')]
        for user in all_users
    ]
    membership_rows = [
        [safe(row['full_name']), safe(row['organization_name']), safe(row['role']), safe(', '.join(row.get('allowed_modules', [])))]
        for row in memberships
    ]
    org_options = ''.join(f'<option value="{org["id"]}">{safe(org["name"])} ({safe(org["plan"])})</option>' for org in all_orgs)
    user_options = ''.join(f'<option value="{user["id"]}">{safe(user["full_name"])} · {safe(user["email"])} </option>' for user in all_users)

    content = f'''
    <section class="split">
      <div class="panel">
        <div class="section-header"><h2>Bloco usuarios</h2>{badge('Admin only', 'warn')}</div>
        <form method="post" action="/users" class="grid-2">
          <label>Nome<input name="full_name" required></label>
          <label>E-mail<input type="email" name="email" required></label>
          <label>Senha<input type="password" name="password" minlength="8" required></label>
          <label>Perfil
            <select name="role">
              <option value="operador">Operador</option>
              <option value="financeiro">Financeiro</option>
              <option value="admin">Admin do tenant</option>
            </select>
          </label>
          <label>Empresa inicial
            <select name="organization_id"><option value="">Sem vinculo inicial</option>{org_options}</select>
          </label>
          <label>Usuario administrador do sistema
            <select name="is_admin"><option value="0" selected>Nao</option><option value="1">Sim</option></select>
          </label>
          <label>Modulos liberados
            <input name="allowed_modules" value="dashboard,counterparties,ledger,statements,reconciliation,reports,diagnostics">
          </label>
          <div style="display:flex;align-items:end;"><button type="submit">Criar usuario</button></div>
        </form>
      </div>
      <div class="panel">
        <div class="section-header"><h2>Bloco empresas</h2>{badge('Tenant', 'info')}</div>
        <form method="post" action="/organizations" class="grid-2">
          <label>Nome<input name="name" required></label>
          <label>Slug<input name="slug" required></label>
          <label>CNPJ<input name="tax_id"></label>
          <label>Plano
            <select name="plan"><option value="basico">Basico</option><option value="profissional" selected>Profissional</option></select>
          </label>
          <label>Usuario responsavel
            <select name="owner_user_id"><option value="">Sem responsavel</option>{user_options}</select>
          </label>
          <div style="display:flex;align-items:end;"><button type="submit">Criar empresa</button></div>
        </form>
      </div>
    </section>
    <section class="table-card"><div class="section-header"><h2>Usuarios</h2>{badge(str(len(all_users)), 'info')}</div>{render_table(['Nome', 'E-mail', 'Perfil'], user_rows)}</section>
    <section class="table-card"><div class="section-header"><h2>Vinculos</h2>{badge(str(len(memberships)), 'info')}</div>{render_table(['Usuario', 'Empresa', 'Role', 'Modulos'], membership_rows)}</section>
    '''
    return private_shell(session, organizations, 'users', content, message)


def render_counterparties(session: dict[str, Any], organizations: list[dict[str, Any]], message: str | None = None) -> str:
    counterparties = listar_contrapartes(int(session['organization_id']))
    rows = [[badge(row['entity_type'], 'info'), safe(row['name']), safe(row['tax_id']), safe(row['notes'])] for row in counterparties]
    content = f'''
    <section class="panel">
      <div class="section-header"><h2>Clientes e fornecedores</h2>{badge('Modulo interno', 'info')}</div>
      <form method="post" action="/counterparties" class="grid-2">
        <label>Tipo
          <select name="entity_type"><option value="cliente">Cliente</option><option value="fornecedor">Fornecedor</option></select>
        </label>
        <label>Nome<input name="name" required></label>
        <label>CPF/CNPJ<input name="tax_id"></label>
        <label>Observacoes<input name="notes"></label>
        <div></div>
        <div style="display:flex;justify-content:flex-end;align-items:end;"><button type="submit">Salvar contraparte</button></div>
      </form>
    </section>
    <section class="table-card"><div class="section-header"><h2>Base da empresa</h2>{badge(str(len(counterparties)), 'info')}</div>{render_table(['Tipo', 'Nome', 'CPF/CNPJ', 'Observacoes'], rows)}</section>
    '''
    return private_shell(session, organizations, 'counterparties', content, message)


def render_ledger(session: dict[str, Any], organizations: list[dict[str, Any]], message: str | None = None) -> str:
    ledger_entries = listar_lancamentos(int(session['organization_id']))
    rows = [[safe(row['entry_date']), format_currency(row['amount']), badge(row['entry_type'], 'info'), safe(row['reference_name']), safe(row['tax_id']), safe(row['source_module'])] for row in ledger_entries]
    content = f'''
    <section class="split">
      <div class="panel">
        <div class="section-header"><h2>Lancamento manual</h2>{badge('Razoes', 'info')}</div>
        <form method="post" action="/ledger" class="grid-2">
          <label>Data<input type="date" name="entry_date" required></label>
          <label>Valor<input type="number" step="0.01" name="amount" required></label>
          <label>Tipo
            <select name="entry_type"><option value="recebimento">Recebimento</option><option value="pagamento">Pagamento</option></select>
          </label>
          <label>Nome / Favorecido<input name="reference_name" required></label>
          <label>CPF/CNPJ<input name="tax_id"></label>
          <label>Documento<input name="document_number"></label>
          <label>Modulo origem<input name="source_module" value="livro_razao"></label>
          <label>Descricao<input name="description"></label>
          <div></div>
          <div style="display:flex;justify-content:flex-end;align-items:end;"><button type="submit">Adicionar lancamento</button></div>
        </form>
      </div>
      <div class="panel">
        <div class="section-header"><h2>Importar livro razao</h2>{badge('CSV / XLSX', 'warn')}</div>
        <form method="post" action="/ledger/import" enctype="multipart/form-data" class="grid-2">
          <label>Arquivo do razao<input type="file" name="file" accept=".csv,.txt,.xlsx,.xlsm" required></label>
          <div style="display:flex;align-items:end;"><button type="submit">Importar</button></div>
        </form>
        <ul class="helper-list">
          <li>aliases aceitos: valor, data, nome, cpf, cnpj, documento, tipo, modulo</li>
          <li>tipos: recebimento/credito ou pagamento/debito</li>
        </ul>
      </div>
    </section>
    <section class="table-card"><div class="section-header"><h2>Lancamentos do tenant</h2>{badge(str(len(ledger_entries)), 'info')}</div>{render_table(['Data', 'Valor', 'Tipo', 'Nome', 'CPF/CNPJ', 'Modulo'], rows)}</section>
    '''
    return private_shell(session, organizations, 'ledger', content, message)


def render_statements(session: dict[str, Any], organizations: list[dict[str, Any]], message: str | None = None) -> str:
    uploads = listar_uploads(int(session['organization_id']))
    latest_upload = obter_ultimo_upload(int(session['organization_id']))
    movements = listar_movimentos(int(session['organization_id']), upload_id=int(latest_upload['id'])) if latest_upload else []
    upload_rows = [[safe(row['created_at']), safe(row['filename']), safe(row['source_format']), safe(row['record_count']), f'<small class="path">{safe(row["raw_path"])} </small>'] for row in uploads]
    movement_rows = [[safe(row['entry_date']), format_currency(row['amount']), badge(row['direction'], 'info'), safe(row['counterparty_name']), safe(row['tax_id']), safe(row['description'])] for row in movements[:80]]
    content = f'''
    <section class="panel">
      <div class="section-header"><h2>Upload de extrato bancario</h2>{badge('CSV, OFX ou XLSX', 'warn')}</div>
      <form method="post" action="/statements" enctype="multipart/form-data" class="grid-2">
        <label>Arquivo<input type="file" name="file" accept=".csv,.ofx,.txt,.xlsx,.xlsm" required></label>
        <div style="display:flex;align-items:end;"><button type="submit">Importar extrato</button></div>
      </form>
      <ul class="helper-list">
        <li>mapeamento smart ETL: VLRDESDOB/VALOR_ORIGINAL -> valor</li>
        <li>DTNEG/DTVENC/DHBAIXA -> data</li>
      </ul>
    </section>
    <section class="table-card"><div class="section-header"><h2>Uploads realizados</h2>{badge(str(len(uploads)), 'info')}</div>{render_table(['Data', 'Arquivo', 'Formato', 'Movimentos', 'Origem'], upload_rows)}</section>
    <section class="table-card"><div class="section-header"><h2>Movimentos do ultimo upload</h2>{badge(str(len(movements)), 'info')}</div>{render_table(['Data', 'Valor', 'Direcao', 'Nome', 'CPF/CNPJ', 'Descricao'], movement_rows)}</section>
    '''
    return private_shell(session, organizations, 'statements', content, message)


def _report_sections(report: dict[str, Any] | None) -> str:
    if not report:
        return '<div class="empty"><strong>Nenhuma conciliacao executada.</strong></div>'
    rows = report.get('rows', [])
    summary = report.get('summary', {})
    conciliados = [row for row in rows if row['status'] in {'conciliado', 'conciliado_manual'}]
    conciliados_manuais = [row for row in rows if row['status'] == 'conciliado_manual']
    nao_extrato = [row for row in rows if row['status'] == 'nao_conciliado_extrato']
    nao_razao = [row for row in rows if row['status'] == 'nao_conciliado_razao']

    def make_rows(items: list[dict[str, Any]]) -> list[list[str]]:
        return [
            [
                badge(item['status'], 'ok' if item['status'] == 'conciliado' else 'warn'),
                format_currency(item.get('statement_amount') or item.get('ledger_amount') or 0),
                safe(item.get('statement_date') or item.get('ledger_date') or ''),
                safe(item.get('counterparty_name') or item.get('reference_name') or ''),
                safe(item.get('statement_tax_id') or item.get('ledger_tax_id') or ''),
                safe(item.get('match_reason', '')),
            ]
            for item in items[:120]
        ]

    return f'''
    <section class="metrics">
      <div class="metric"><span class="muted">Conciliados</span><strong>{safe(summary.get('conciliado_count', 0))}</strong><small class="muted">{format_currency(summary.get('conciliado_amount', 0))}</small></div>
      <div class="metric"><span class="muted">Ajustes manuais</span><strong>{safe(summary.get('conciliado_manual_count', 0))}</strong><small class="muted">persistidos como override</small></div>
      <div class="metric"><span class="muted">Nao conciliados no extrato</span><strong>{safe(summary.get('nao_conciliado_extrato_count', 0))}</strong><small class="muted">ajuste ou classifique</small></div>
      <div class="metric"><span class="muted">Nao conciliados no razao</span><strong>{safe(summary.get('nao_conciliado_razao_count', 0))}</strong><small class="muted">verifique lancamentos faltantes</small></div>
    </section>
    <section class="table-card"><div class="section-header"><h2>Conciliados</h2>{badge(str(len(conciliados)), 'ok')}</div>{render_table(['Status', 'Valor', 'Data', 'Nome', 'CPF/CNPJ', 'Motivo'], make_rows(conciliados))}</section>
    <section class="table-card"><div class="section-header"><h2>Conciliados manualmente</h2>{badge(str(len(conciliados_manuais)), 'info')}</div>{render_table(['Status', 'Valor', 'Data', 'Nome', 'CPF/CNPJ', 'Motivo'], make_rows(conciliados_manuais))}</section>
    <section class="table-card"><div class="section-header"><h2>Sem correspondencia no extrato</h2>{badge(str(len(nao_extrato)), 'warn')}</div>{render_table(['Status', 'Valor', 'Data', 'Nome', 'CPF/CNPJ', 'Motivo'], make_rows(nao_extrato))}</section>
    <section class="table-card"><div class="section-header"><h2>Sem correspondencia no razao</h2>{badge(str(len(nao_razao)), 'warn')}</div>{render_table(['Status', 'Valor', 'Data', 'Nome', 'CPF/CNPJ', 'Motivo'], make_rows(nao_razao))}</section>
    '''


def _manual_assist_section(report: dict[str, Any] | None) -> str:
    if not report:
        return ''
    rows = report.get('rows', [])
    unmatched_statements = [row for row in rows if row['status'] == 'nao_conciliado_extrato']
    unmatched_ledgers = [row for row in rows if row['status'] == 'nao_conciliado_razao']
    manual_pairs = report.get('manual_pairs', [])
    if not unmatched_statements and not manual_pairs:
        return ''

    ledger_options = ''.join(
        f'<option value="{row["ledger_entry_id"]}">{safe(row.get("ledger_date", ""))} · {format_currency(row.get("ledger_amount", 0))} · {safe(row.get("reference_name", ""))}</option>'
        for row in unmatched_ledgers
        if row.get('ledger_entry_id')
    )
    forms = []
    for row in unmatched_statements[:12]:
        statement_id = row.get('statement_entry_id')
        if not statement_id:
            continue
        forms.append(
            f'''
            <form method="post" action="/reconciliation/manual" class="grid-3">
              <input type="hidden" name="statement_entry_id" value="{safe(statement_id)}">
              <label>Lancamento do extrato
                <input value="{safe(row.get('statement_date', ''))} · {format_currency(row.get('statement_amount', 0))} · {safe(row.get('counterparty_name', ''))}" readonly>
              </label>
              <label>Lancamento do razao
                <select name="ledger_entry_id" required>
                  <option value="">Selecione um lancamento pendente</option>
                  {ledger_options}
                </select>
              </label>
              <label>Observacao
                <input name="note" placeholder="Ex.: tarifa, baixa manual, transferencia interna">
              </label>
              <div></div>
              <div></div>
              <div style="display:flex;justify-content:flex-end;align-items:end;"><button type="submit">Conciliar manualmente</button></div>
            </form>
            '''
        )

    manual_rows = [
        [
            safe(row.get('statement_date', '')),
            format_currency(row.get('statement_amount', 0)),
            safe(row.get('counterparty_name', '')),
            safe(row.get('ledger_date', '')),
            format_currency(row.get('ledger_amount', 0)),
            safe(row.get('reference_name', '')),
        ]
        for row in manual_pairs
    ]

    return f'''
    <section class="panel">
      <div class="section-header"><h2>Conciliacao manual assistida</h2>{badge('Override persistente', 'info')}</div>
      <p class="muted">Use este bloco quando a regra automatica nao fechar o match mas voce souber que o extrato e o razao representam o mesmo evento.</p>
      {''.join(forms) if forms else '<div class="empty"><strong>Sem pendencias de extrato para ajuste manual.</strong></div>'}
    </section>
    <section class="table-card"><div class="section-header"><h2>Overrides ativos</h2>{badge(str(len(manual_pairs)), 'info')}</div>{render_table(['Data extrato', 'Valor extrato', 'Nome extrato', 'Data razao', 'Valor razao', 'Nome razao'], manual_rows)}</section>
    '''


def render_reconciliation(session: dict[str, Any], organizations: list[dict[str, Any]], message: str | None = None) -> str:
    uploads = listar_uploads(int(session['organization_id']))
    options = ''.join(f'<option value="{row["id"]}">{safe(row["filename"])} · {safe(row["created_at"])} · {safe(row["record_count"])} mov.</option>' for row in uploads)
    report = obter_ultimo_relatorio(int(session['organization_id']))
    content = f'''
    <section class="panel">
      <div class="section-header"><h2>Executar conciliacao</h2>{badge('Motor de score', 'ok')}</div>
      <form method="post" action="/reconciliation/run" class="grid-2">
        <label>Extrato base
          <select name="upload_id"><option value="">Usar ultimo upload</option>{options}</select>
        </label>
        <div style="display:flex;align-items:end;"><button type="submit">Rodar conciliacao</button></div>
      </form>
      <ul class="helper-list">
        <li>score por valor, data, nome, CPF/CNPJ e documento</li>
        <li>debito <-> pagamento | credito <-> recebimento</li>
      </ul>
    </section>
    {_manual_assist_section(report)}
    {_report_sections(report)}
    '''
    return private_shell(session, organizations, 'reconciliation', content, message)


def render_reports(session: dict[str, Any], organizations: list[dict[str, Any]], message: str | None = None) -> str:
    report = obter_ultimo_relatorio(int(session['organization_id']))
    content = ''
    if report:
        content += f'''
        <section class="panel">
          <div class="section-header"><h2>Artefatos gerados</h2>{badge('Output', 'info')}</div>
          <p class="muted">JSON consolidado</p><small class="path">{safe(report.get('output_json_path', ''))}</small>
          <p class="muted" style="margin-top:16px;">CSV consolidado</p><small class="path">{safe(report.get('output_csv_path', ''))}</small>
        </section>
        '''
    content += _report_sections(report)
    return private_shell(session, organizations, 'reports', content, message)


def render_diagnostics(session: dict[str, Any], organizations: list[dict[str, Any]], message: str | None = None) -> str:
    cards = [
        diagnostico_usuarios(),
        diagnostico_empresas(),
        diagnostico_contrapartes(int(session['organization_id'])),
        diagnostico_razao(int(session['organization_id'])),
        diagnostico_extratos(int(session['organization_id'])),
        diagnostico_conciliacao(int(session['organization_id'])),
    ]
    blocks = []
    for card in cards:
        tipos = '<br>'.join(f'{safe(key)}: {safe(value)}' for key, value in card.get('tipos', {}).items()) or '-'
        nulos = '<br>'.join(f'{safe(key)}: {safe(value)}' for key, value in card.get('nulos', {}).items()) or '-'
        blocks.append(
            f'''
            <section class="panel">
              <div class="section-header"><h2>diagnostico_{safe(card['modulo'])}()</h2>{badge(f"{card['linhas']} linhas", 'info')}</div>
              <p class="muted">Dimensoes: {safe(card['linhas'])} x {safe(card['colunas'])}</p>
              <p class="muted">Tipos:<br>{tipos}</p>
              <p class="muted">Valores nulos:<br>{nulos}</p>
            </section>
            '''
        )
    return private_shell(session, organizations, 'diagnostics', ''.join(blocks), message)


def parse_request(handler: BaseHTTPRequestHandler) -> tuple[dict[str, str], dict[str, dict[str, Any]]]:
    length = int(handler.headers.get('Content-Length', '0'))
    body = handler.rfile.read(length)
    content_type = handler.headers.get('Content-Type', '')

    if 'multipart/form-data' in content_type:
        message = BytesParser(policy=default).parsebytes(f'Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n'.encode('utf-8') + body)
        fields: dict[str, str] = {}
        files: dict[str, dict[str, Any]] = {}
        for part in message.iter_parts():
            disposition = part.get('Content-Disposition', '')
            name_match = re.search(r'name="([^"]+)"', disposition)
            if not name_match:
                continue
            name = name_match.group(1)
            filename_match = re.search(r'filename="([^"]*)"', disposition)
            payload = part.get_payload(decode=True) or b''
            if filename_match and filename_match.group(1):
                files[name] = {'filename': filename_match.group(1), 'content': payload}
            else:
                fields[name] = payload.decode(part.get_content_charset() or 'utf-8', errors='ignore')
        return fields, files

    fields = {key: values[0] for key, values in parse_qs(body.decode('utf-8'), keep_blank_values=True).items()}
    return fields, {}


class WebHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        path, message = self._path_and_message()
        users_count = count_users()
        session = self._session()

        if path == '/static/style.css':
            self._send_static()
            return
        if path == '/health':
            self._send_text('ok')
            return
        if users_count == 0 and path != '/setup':
            self._redirect('/setup')
            return
        if path == '/setup':
            if users_count > 0:
                self._redirect('/login')
                return
            self._send_html(render_setup(message))
            return
        if path == '/login':
            if session:
                self._redirect('/')
                return
            self._send_html(render_login(message))
            return
        if not session:
            self._redirect('/login')
            return

        organizations = list_user_organizations(int(session['user_id']))
        if path == '/':
            self._send_html(render_dashboard(session, organizations, message))
            return
        if path == '/users':
            if not session.get('is_admin'):
                self._redirect('/?message=Acesso%20restrito.')
                return
            self._send_html(render_users(session, organizations, message))
            return
        if path == '/counterparties':
            self._send_html(render_counterparties(session, organizations, message))
            return
        if path == '/ledger':
            self._send_html(render_ledger(session, organizations, message))
            return
        if path == '/statements':
            self._send_html(render_statements(session, organizations, message))
            return
        if path == '/reconciliation':
            self._send_html(render_reconciliation(session, organizations, message))
            return
        if path == '/reports':
            self._send_html(render_reports(session, organizations, message))
            return
        if path == '/diagnostics':
            self._send_html(render_diagnostics(session, organizations, message))
            return
        self._send_html(page('Nao encontrado', '<main class="auth-shell"><div class="empty"><strong>Pagina nao encontrada.</strong></div></main>'), status=HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        path, _ = self._path_and_message()
        fields, files = parse_request(self)

        if path == '/setup':
            if count_users() > 0:
                self._redirect('/login')
                return
            email = fields.get('email', '').strip().lower()
            if get_user_by_email(email):
                self._send_html(render_setup('Esse e-mail ja esta em uso.'))
                return
            if len(fields.get('password', '')) < 8:
                self._send_html(render_setup('A senha precisa ter ao menos 8 caracteres.'))
                return
            user_id, organization_id = create_initial_admin(
                full_name=fields.get('full_name', ''),
                email=email,
                password_hash=hash_password(fields.get('password', '')),
                organization_name=fields.get('organization_name', ''),
                organization_slug=slugify(fields.get('organization_slug') or fields.get('organization_name', 'empresa')),
                tax_id=''.join(char for char in fields.get('tax_id', '') if char.isdigit()),
                plan=fields.get('plan', 'profissional'),
            )
            token = generate_session_token()
            create_session(token, user_id, organization_id, compute_session_expiry())
            self._redirect('/', cookie_token=token)
            return

        if path == '/login':
            user = get_user_by_email(fields.get('email', '').strip().lower())
            if not user or not verify_password(fields.get('password', ''), str(user['password_hash'])):
                self._send_html(render_login('Credenciais invalidas.'))
                return
            organizations = list_user_organizations(int(user['id']))
            if not organizations:
                self._send_html(render_login('Usuario sem empresa vinculada.'))
                return
            token = generate_session_token()
            create_session(token, int(user['id']), int(organizations[0]['id']), compute_session_expiry())
            self._redirect('/', cookie_token=token)
            return

        session = self._session()
        if not session:
            self._redirect('/login')
            return

        if path == '/logout':
            delete_session(str(session['token']))
            self._redirect('/login', clear_cookie=True)
            return
        if path == '/switch-organization':
            organization_id = int(fields.get('organization_id', '0') or 0)
            if organization_id and user_has_organization(int(session['user_id']), organization_id):
                switch_session_organization(str(session['token']), organization_id)
            self._redirect('/')
            return
        if path == '/users':
            if not session.get('is_admin'):
                self._redirect('/?message=' + redirect_message('Acesso restrito.'))
                return
            email = fields.get('email', '').strip().lower()
            if get_user_by_email(email):
                self._redirect('/users?message=' + redirect_message('E-mail ja cadastrado.'))
                return
            modules = [value.strip() for value in fields.get('allowed_modules', '').split(',') if value.strip()]
            criar_usuario(fields.get('full_name', ''), email, fields.get('password', ''), is_admin=fields.get('is_admin', '0') == '1', organization_id=int(fields.get('organization_id', '0') or 0) or None, role=fields.get('role', 'operador'), allowed_modules=modules)
            self._redirect('/users?message=' + redirect_message('Usuario criado.'))
            return
        if path == '/organizations':
            if not session.get('is_admin'):
                self._redirect('/?message=' + redirect_message('Acesso restrito.'))
                return
            criar_empresa(fields.get('name', ''), slugify(fields.get('slug') or fields.get('name', 'empresa')), ''.join(char for char in fields.get('tax_id', '') if char.isdigit()), plan=fields.get('plan', 'profissional'), created_by_user_id=int(session['user_id']), owner_user_id=int(fields.get('owner_user_id', '0') or 0) or None)
            self._redirect('/users?message=' + redirect_message('Empresa criada.'))
            return
        if path == '/counterparties':
            criar_contraparte(int(session['organization_id']), entity_type=fields.get('entity_type', 'cliente'), name=fields.get('name', ''), tax_id=''.join(char for char in fields.get('tax_id', '') if char.isdigit()), notes=fields.get('notes', ''))
            self._redirect('/counterparties?message=' + redirect_message('Contraparte salva.'))
            return
        if path == '/ledger':
            criar_lancamento_manual(
                int(session['organization_id']),
                {
                    'entry_date': fields.get('entry_date', ''),
                    'amount': abs(float(fields.get('amount', '0') or 0)),
                    'entry_type': fields.get('entry_type', 'recebimento'),
                    'description': fields.get('description', ''),
                    'reference_name': fields.get('reference_name', ''),
                    'tax_id': ''.join(char for char in fields.get('tax_id', '') if char.isdigit()),
                    'document_number': fields.get('document_number', ''),
                    'source_module': fields.get('source_module', 'livro_razao'),
                    'status': 'aberto',
                    'raw_payload': fields,
                },
            )
            self._redirect('/ledger?message=' + redirect_message('Lancamento incluido.'))
            return
        if path == '/ledger/import':
            file_data = files.get('file')
            if not file_data:
                self._redirect('/ledger?message=' + redirect_message('Envie um arquivo CSV ou XLSX.'))
                return
            importar_razao(int(session['organization_id']), str(session['organization_slug']), file_data['filename'], file_data['content'])
            self._redirect('/ledger?message=' + redirect_message('Livro razao importado.'))
            return
        if path == '/statements':
            file_data = files.get('file')
            if not file_data:
                self._redirect('/statements?message=' + redirect_message('Envie um arquivo de extrato.'))
                return
            if len(file_data['content']) > settings.upload_limit_mb * 1024 * 1024:
                self._redirect('/statements?message=' + redirect_message('Arquivo excede o limite configurado.'))
                return
            importar_extrato(int(session['organization_id']), str(session['organization_slug']), int(session['user_id']), file_data['filename'], file_data['content'])
            self._redirect('/statements?message=' + redirect_message('Extrato importado.'))
            return
        if path == '/reconciliation/run':
            upload_id = int(fields.get('upload_id', '0') or 0) or None
            try:
                executar_conciliacao(int(session['organization_id']), str(session['organization_slug']), int(session['user_id']), upload_id=upload_id)
            except ValueError as exc:
                self._redirect('/reconciliation?message=' + redirect_message(str(exc)))
                return
            self._redirect('/reconciliation?message=' + redirect_message('Conciliacao executada com sucesso.'))
            return
        if path == '/reconciliation/manual':
            try:
                registrar_conciliacao_manual(
                    int(session['organization_id']),
                    str(session['organization_slug']),
                    int(session['user_id']),
                    statement_entry_id=int(fields.get('statement_entry_id', '0') or 0),
                    ledger_entry_id=int(fields.get('ledger_entry_id', '0') or 0),
                    note=fields.get('note', ''),
                )
            except ValueError as exc:
                self._redirect('/reconciliation?message=' + redirect_message(str(exc)))
                return
            self._redirect('/reconciliation?message=' + redirect_message('Conciliacao manual registrada e reaplicada.'))
            return

        self._send_text('Nao encontrado', status=HTTPStatus.NOT_FOUND)

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _path_and_message(self) -> tuple[str, str | None]:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        return parsed.path, query.get('message', [None])[0]

    def _session(self) -> dict[str, Any] | None:
        cookie_header = self.headers.get('Cookie', '')
        cookie = SimpleCookie()
        cookie.load(cookie_header)
        token = cookie.get(settings.session_cookie)
        if not token or not token.value:
            return None
        return get_session(token.value)

    def _send_static(self) -> None:
        content = STATIC_FILE.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header('Content-Type', 'text/css; charset=utf-8')
        self.send_header('Content-Length', str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _send_text(self, body: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        payload = body.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _send_html(self, body: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        payload = body.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _redirect(self, location: str, *, cookie_token: str | None = None, clear_cookie: bool = False) -> None:
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header('Location', location)
        if cookie_token:
            secure = '; Secure' if settings.cookie_secure else ''
            self.send_header('Set-Cookie', f'{settings.session_cookie}={cookie_token}; Path=/; HttpOnly; SameSite=Lax{secure}')
        if clear_cookie:
            self.send_header('Set-Cookie', f'{settings.session_cookie}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0')
        self.end_headers()


def run_server(host: str, port: int) -> None:
    server = ThreadingHTTPServer((host, port), WebHandler)
    print(f'Servidor ativo em http://{host}:{port}')
    server.serve_forever()
