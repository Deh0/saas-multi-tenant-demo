import { FormEvent, useCallback, useEffect, useState } from 'react';

import Indicador from '../../components/Indicador';
import Mensagem from '../../components/Mensagem';
import { staffApi } from '../../services/api';
import { Cargo, Funcionario } from '../../types';

// Funcionários e cargos (RF082 a RF086). Só o dono vê esta aba.
// Cada cargo libera módulos do ERP; um funcionário pode ter permissões individuais.

const VAZIO = { name: '', surname: '', email: '', cpf: '', employee_function: '', role: '' };

export default function Funcionarios() {
  const [modulos, setModulos] = useState<{ id: string; nome: string }[]>([]);
  const [cargos, setCargos] = useState<Cargo[]>([]);
  const [lista, setLista] = useState<Funcionario[]>([]);
  const [mostrar, setMostrar] = useState<'active' | 'inactive'>('active');
  const [indicadores, setIndicadores] = useState<{ ativos: number; desativados: number; novos: number } | null>(null);
  const [novo, setNovo] = useState(VAZIO);
  const [novoCargo, setNovoCargo] = useState<{ name: string; permissions: string[] }>({ name: '', permissions: [] });
  const [senha, setSenha] = useState<{ nome: string; senha: string } | null>(null);
  const [perfil, setPerfil] = useState<Funcionario | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const carregar = useCallback(() => {
    Promise.all([staffApi.modulos(), staffApi.cargos(), staffApi.funcionarios(mostrar), staffApi.indicadores(30)])
      .then(([m, c, f, i]) => {
        setModulos(m);
        setCargos(c);
        setLista(f.results);
        setIndicadores(i);
      })
      .catch((e) => setErro((e as Error).message));
  }, [mostrar]);
  useEffect(carregar, [carregar]);

  const executar = async (acao: () => Promise<unknown>, sucesso: string) => {
    setErro(null);
    setAviso(null);
    try {
      await acao();
      setAviso(sucesso);
      carregar();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const cadastrar = (e: FormEvent) => {
    e.preventDefault();
    executar(async () => {
      const f = await staffApi.cadastrar({ ...novo, role: novo.role ? Number(novo.role) : null });
      setSenha({ nome: f.nome, senha: f.senha_provisoria ?? '' });
      setNovo(VAZIO);
    }, 'Funcionário cadastrado. Ele recebeu um e-mail de boas-vindas.');
  };

  const criarCargo = (e: FormEvent) => {
    e.preventDefault();
    executar(async () => {
      await staffApi.criarCargo(novoCargo);
      setNovoCargo({ name: '', permissions: [] });
    }, 'Cargo criado.');
  };

  const excluirCargo = async (cargo: Cargo) => {
    setErro(null);
    try {
      await staffApi.excluirCargo(cargo.id);
      carregar();
    } catch (e) {
      // RF084: se houver funcionários, o servidor lista quem será afetado e pede confirmação
      if (window.confirm(`${(e as Error).message}\n\nExcluir mesmo assim?`)) {
        executar(() => staffApi.excluirCargo(cargo.id, true), 'Cargo excluído.');
      }
    }
  };

  const nomeModulo = (id: string) => modulos.find((m) => m.id === id)?.nome ?? id;

  return (
    <div className="gestao">
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={aviso} />
      {senha && (
        <section className="senha-provisoria" role="status">
          <strong>Senha provisória de {senha.nome}:</strong> <code>{senha.senha}</code>{' '}
          <button type="button" className="link" onClick={() => navigator.clipboard?.writeText(senha.senha)}>
            Copiar
          </button>
          <p className="detalhe">
            Ela aparece só agora. Entregue pessoalmente ou por um canal seguro; no primeiro acesso o funcionário cria a
            própria senha.
          </p>
          <button type="button" className="link" onClick={() => setSenha(null)}>
            Já anotei, fechar
          </button>
        </section>
      )}

      {indicadores && (
        <div className="indicadores">
          <Indicador rotulo="Funcionários ativos" valor={String(indicadores.ativos)} />
          <Indicador rotulo="Desativados" valor={String(indicadores.desativados)} />
          <Indicador rotulo="Cadastrados em 30 dias" valor={String(indicadores.novos)} />
        </div>
      )}

      <div className="barra-gestao">
        <h2>{mostrar === 'active' ? 'Funcionários ativos' : 'Funcionários desativados'}</h2>
        <button type="button" className="link" onClick={() => setMostrar(mostrar === 'active' ? 'inactive' : 'active')}>
          {mostrar === 'active' ? 'Ver desativados' : 'Ver ativos'}
        </button>
      </div>
      <table className="tabela">
        <thead>
          <tr>
            <th>Funcionário</th>
            <th>Cargo</th>
            <th>Acesso a</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {lista.map((f) => (
            <tr key={f.id}>
              <td>
                <button type="button" className="link" onClick={() => staffApi.funcionario(f.id).then(setPerfil)}>
                  {f.nome}
                </button>
                <div className="detalhe">
                  {f.email} · {f.dois_fatores ? '2FA ativo' : 'sem 2FA'} ·{' '}
                  {f.ultimo_acesso ? `último acesso ${new Date(f.ultimo_acesso).toLocaleDateString('pt-BR')}` : 'nunca acessou'}
                </div>
              </td>
              <td>
                <select
                  aria-label={`Cargo de ${f.nome}`}
                  value={f.role ?? ''}
                  onChange={(e) =>
                    executar(() => staffApi.alterar(f.id, { role: e.target.value ? Number(e.target.value) : null }), 'Cargo alterado.')
                  }
                >
                  <option value="">Sem cargo</option>
                  {cargos.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </td>
              <td>
                {f.modulos.length ? f.modulos.map(nomeModulo).join(', ') : '—'}
                {f.permissions_override !== null && <div className="detalhe">permissões individuais</div>}
              </td>
              <td>
                {f.status === 'active' ? (
                  <>
                    <button
                      type="button"
                      className="link"
                      onClick={() =>
                        window.confirm(`Gerar nova senha provisória para ${f.nome}? As sessões abertas serão encerradas.`) &&
                        executar(async () => {
                          const r = await staffApi.novaSenha(f.id);
                          setSenha({ nome: f.nome, senha: r.senha_provisoria });
                        }, 'Nova senha provisória gerada.')
                      }
                    >
                      Nova senha
                    </button>
                    <button
                      type="button"
                      className="link"
                      onClick={() =>
                        window.confirm(`Desativar ${f.nome}? O acesso é encerrado na hora; o histórico fica guardado.`) &&
                        executar(() => staffApi.desativar(f.id), 'Funcionário desativado.')
                      }
                    >
                      Desativar
                    </button>
                  </>
                ) : (
                  <button type="button" className="link" onClick={() => executar(() => staffApi.reativar(f.id), 'Funcionário reativado.')}>
                    Reativar
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {lista.length === 0 && <p>Nenhum funcionário nesta lista.</p>}

      {perfil && (
        <section className="caixa-gestao">
          <h2>
            {perfil.nome} {perfil.cargo && <span className="selo">{perfil.cargo}</span>}
          </h2>
          <p className="detalhe">
            Admissão: {perfil.admission_date ? perfil.admission_date.split('-').reverse().join('/') : '—'}
            {perfil.termination_date && ` · Desligamento: ${perfil.termination_date.split('-').reverse().join('/')}`}
          </p>
          {perfil.desempenho && (
            <p>
              Vendas no balcão nos últimos {perfil.desempenho.dias} dias: <strong>{perfil.desempenho.vendas}</strong> (
              {Number(perfil.desempenho.total).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })})
            </p>
          )}
          <h3>Atividades recentes</h3>
          <ul className="lista-simples">
            {(perfil.atividades ?? []).map((a, i) => (
              <li key={i}>
                {new Date(a.data).toLocaleString('pt-BR')} · {a.acao}
                {a.detalhes && Object.keys(a.detalhes).length > 0 && (
                  <span className="detalhe"> · {Object.entries(a.detalhes).map(([k, v]) => `${k}: ${String(v)}`).join(', ')}</span>
                )}
              </li>
            ))}
            {(perfil.atividades ?? []).length === 0 && <li className="detalhe">Nenhuma atividade registrada.</li>}
          </ul>
          <button type="button" className="link" onClick={() => setPerfil(null)}>
            Fechar
          </button>
        </section>
      )}

      <div className="duas-colunas">
        <form className="formulario-linha" onSubmit={cadastrar}>
          <h2>Novo funcionário</h2>
          <label>
            Nome
            <input required value={novo.name} onChange={(e) => setNovo({ ...novo, name: e.target.value })} />
          </label>
          <label>
            Sobrenome
            <input required value={novo.surname} onChange={(e) => setNovo({ ...novo, surname: e.target.value })} />
          </label>
          <label className="largo">
            E-mail (usado no login)
            <input required type="email" value={novo.email} onChange={(e) => setNovo({ ...novo, email: e.target.value })} />
          </label>
          <label>
            CPF
            <input required value={novo.cpf} onChange={(e) => setNovo({ ...novo, cpf: e.target.value })} />
          </label>
          <label>
            Função
            <input value={novo.employee_function} onChange={(e) => setNovo({ ...novo, employee_function: e.target.value })} />
          </label>
          <label>
            Cargo
            <select value={novo.role} onChange={(e) => setNovo({ ...novo, role: e.target.value })}>
              <option value="">Sem cargo</option>
              {cargos.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <button type="submit">Cadastrar e gerar senha</button>
        </form>

        <section className="caixa-gestao">
          <h2>Cargos e acessos</h2>
          <ul className="lista-simples">
            {cargos.map((c) => (
              <li key={c.id}>
                <strong>{c.name}</strong> ({c.funcionarios} ativo(s)): {c.permissions.length ? c.permissions.map(nomeModulo).join(', ') : 'nenhum módulo'}{' '}
                <button type="button" className="link" onClick={() => excluirCargo(c)}>
                  Excluir
                </button>
              </li>
            ))}
          </ul>
          <form className="formulario-linha" onSubmit={criarCargo}>
            <label className="largo">
              Novo cargo
              <input required placeholder="Ex.: Contador, Vendedor" value={novoCargo.name} onChange={(e) => setNovoCargo({ ...novoCargo, name: e.target.value })} />
            </label>
            {modulos.map((m) => (
              <label key={m.id} className="opcao">
                <input
                  type="checkbox"
                  checked={novoCargo.permissions.includes(m.id)}
                  onChange={(e) =>
                    setNovoCargo({
                      ...novoCargo,
                      permissions: e.target.checked ? [...novoCargo.permissions, m.id] : novoCargo.permissions.filter((p) => p !== m.id),
                    })
                  }
                />
                {m.nome}
              </label>
            ))}
            <button type="submit" className="secundario">
              Criar cargo
            </button>
          </form>
          <p className="detalhe">
            Produtos, estoque, pedidos, cupons e avaliações ficam disponíveis para toda a equipe. Funcionários e cargos são
            só do dono.
          </p>
        </section>
      </div>
    </div>
  );
}
