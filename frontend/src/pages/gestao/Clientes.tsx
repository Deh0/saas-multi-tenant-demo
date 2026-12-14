import { FormEvent, useCallback, useEffect, useState } from 'react';

import BotaoImprimir from '../../components/BotaoImprimir';
import Indicador from '../../components/Indicador';
import Mensagem from '../../components/Mensagem';
import { customersApi, formatarPreco } from '../../services/api';
import { ClienteResumo, IndicadoresClientes, PerfilCliente } from '../../types';

// Clientes (RF064) com privacidade por padrão (LGPD): CPF, e-mail e telefone aparecem
// mascarados; contato e endereço completos só com pedido em andamento; o CPF completo
// exige uma ação explícita e fica registrado quem viu.

export default function Clientes() {
  const [dias, setDias] = useState(30);
  const [indicadores, setIndicadores] = useState<IndicadoresClientes | null>(null);
  const [busca, setBusca] = useState('');
  const [soRecorrentes, setSoRecorrentes] = useState(false);
  const [clientes, setClientes] = useState<ClienteResumo[]>([]);
  const [perfil, setPerfil] = useState<PerfilCliente | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  const carregar = useCallback(() => {
    Promise.all([
      customersApi.indicadores(dias),
      customersApi.listar({ search: busca || undefined, recurring: soRecorrentes ? '1' : undefined }),
    ])
      .then(([i, c]) => {
        setIndicadores(i);
        setClientes(c.results);
      })
      .catch((e) => setErro((e as Error).message));
    // a busca é disparada pelo formulário, não a cada letra
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dias, soRecorrentes]);
  useEffect(carregar, [carregar]);

  const abrir = (id: number) =>
    customersApi
      .perfil(id)
      .then(setPerfil)
      .catch((e) => setErro((e as Error).message));

  return (
    <div className="gestao">
      <Mensagem texto={erro} />
      {indicadores && (
        <>
          <div className="barra-gestao">
            <label className="periodo">
              Período
              <select value={dias} onChange={(e) => setDias(Number(e.target.value))}>
                <option value={7}>7 dias</option>
                <option value={30}>30 dias</option>
                <option value={90}>90 dias</option>
              </select>
            </label>
            <RegraRecorrente regra={indicadores.regra_recorrente} aoSalvar={carregar} />
            <BotaoImprimir titulo="Clientes" />
          </div>
          <div className="indicadores">
            <Indicador rotulo="Clientes cadastrados" valor={indicadores.total.toLocaleString('pt-BR')} />
            <Indicador rotulo={`Novos em ${indicadores.dias} dias`} valor={indicadores.novos.toLocaleString('pt-BR')} />
            <Indicador rotulo="Recorrentes" valor={indicadores.recorrentes.toLocaleString('pt-BR')}>
              <span className="variacao">
                {indicadores.regra_recorrente.pedidos_minimos}+ pedidos em {indicadores.regra_recorrente.dias} dias
              </span>
            </Indicador>
          </div>
        </>
      )}

      <form
        className="filtros"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          carregar();
        }}
      >
        <input placeholder="Buscar por nome, e-mail ou CPF" value={busca} onChange={(e) => setBusca(e.target.value)} />
        <label className="opcao">
          <input type="checkbox" checked={soRecorrentes} onChange={(e) => setSoRecorrentes(e.target.checked)} /> Só recorrentes
        </label>
        <button type="submit">Buscar</button>
      </form>

      <div className="duas-colunas">
        <table className="tabela">
          <thead>
            <tr>
              <th>Cliente</th>
              <th className="numero">Pedidos</th>
              <th className="numero">Total</th>
            </tr>
          </thead>
          <tbody>
            {clientes.map((c) => (
              <tr key={c.id}>
                <td>
                  <button type="button" className="link" onClick={() => abrir(c.id)}>
                    {c.nome}
                  </button>
                  {c.recorrente && <span className="selo">Recorrente</span>}
                  <div className="detalhe">
                    {c.email} · CPF {c.cpf}
                  </div>
                </td>
                <td className="numero">{c.pedidos}</td>
                <td className="numero">{formatarPreco(c.total_gasto)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {perfil ? <Perfil perfil={perfil} /> : <p className="detalhe">Clique em um cliente para ver o perfil.</p>}
      </div>
      {clientes.length === 0 && <p>Nenhum cliente encontrado.</p>}
    </div>
  );
}

function RegraRecorrente({ regra, aoSalvar }: { regra: { pedidos_minimos: number; dias: number }; aoSalvar: () => void }) {
  const [pedidos, setPedidos] = useState(String(regra.pedidos_minimos));
  const [dias, setDias] = useState(String(regra.dias));
  return (
    <form
      className="regra-recorrente"
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        customersApi.configurar({ pedidos_minimos: Number(pedidos), dias: Number(dias) }).then(aoSalvar);
      }}
    >
      Recorrente: a partir de{' '}
      <input type="number" min="1" value={pedidos} onChange={(e) => setPedidos(e.target.value)} aria-label="Pedidos" /> pedidos em{' '}
      <input type="number" min="1" value={dias} onChange={(e) => setDias(e.target.value)} aria-label="Dias" /> dias{' '}
      <button type="submit" className="secundario">
        Salvar
      </button>
    </form>
  );
}

function Perfil({ perfil }: { perfil: PerfilCliente }) {
  const [cpf, setCpf] = useState(perfil.contato.cpf);
  const [cupom, setCupom] = useState({ discount_type: 'percentage', discount_value: '10', days: '30' });
  const [mensagem, setMensagem] = useState<string | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => setCpf(perfil.contato.cpf), [perfil]);

  const revelar = async () => {
    if (!window.confirm('Revelar o CPF completo? O acesso fica registrado com o seu nome.')) return;
    try {
      setCpf((await customersApi.revelarCpf(perfil.id)).cpf);
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const darCupom = async (e: FormEvent) => {
    e.preventDefault();
    setErro(null);
    try {
      const r = await customersApi.cupom(perfil.id, { ...cupom, days: Number(cupom.days) });
      setMensagem(`Cupom ${r.code} criado e enviado por e-mail ao cliente.`);
    } catch (err) {
      setErro((err as Error).message);
    }
  };

  return (
    <section className="caixa-gestao perfil-cliente">
      <h2>
        {perfil.nome} {perfil.recorrente && <span className="selo">Recorrente</span>}
      </h2>
      <p className="detalhe">
        Cliente desde {new Date(perfil.cliente_desde).toLocaleDateString('pt-BR')} · e-mail{' '}
        {perfil.email_confirmado ? 'confirmado' : 'não confirmado'} · {perfil.aceita_ofertas ? 'aceita' : 'não aceita'} ofertas
      </p>

      <h3>Contato</h3>
      {!perfil.pedido_em_andamento && (
        <p className="detalhe">Dados completos aparecem só enquanto houver pedido em andamento (LGPD).</p>
      )}
      <p>
        {perfil.contato.email} · {perfil.contato.telefone || 'sem telefone'}
        <br />
        CPF {cpf}{' '}
        {perfil.pedido_em_andamento && cpf.includes('*') && (
          <button type="button" className="link" onClick={revelar}>
            Revelar para conferência
          </button>
        )}
      </p>
      {perfil.contato.enderecos.map((e) => (
        <p key={e} className="detalhe">
          {e}
        </p>
      ))}

      <h3>Resumo</h3>
      <p>
        {perfil.resumo.pedidos} pedido(s) · {formatarPreco(perfil.resumo.total_gasto)} · {perfil.resumo.cancelados} cancelado(s) ·{' '}
        {perfil.resumo.itens_no_carrinho} item(ns) no carrinho · {perfil.resumo.pagamentos_recusados} pagamento(s) recusado(s) ·{' '}
        {perfil.resumo.cupons_usados} cupom(ns) usado(s)
      </p>

      <h3>Pedidos</h3>
      <ul className="lista-simples">
        {perfil.pedidos.map((p) => (
          <li key={p.id}>
            #{p.id} · {new Date(p.data).toLocaleDateString('pt-BR')} · {p.status} · {formatarPreco(p.total)}
          </li>
        ))}
        {perfil.pedidos.length === 0 && <li className="detalhe">Nenhum pedido.</li>}
      </ul>

      {perfil.avaliacoes.length > 0 && (
        <>
          <h3>Avaliações</h3>
          <ul className="lista-simples">
            {perfil.avaliacoes.map((a, i) => (
              <li key={i}>
                {a.produto}: {a.nota}★ ({a.status})
              </li>
            ))}
          </ul>
        </>
      )}

      <form className="formulario-linha" onSubmit={darCupom}>
        <h3>Dar um cupom exclusivo</h3>
        <label>
          Tipo
          <select value={cupom.discount_type} onChange={(e) => setCupom({ ...cupom, discount_type: e.target.value })}>
            <option value="percentage">Porcentagem</option>
            <option value="fixed">Valor fixo</option>
            <option value="free_shipping">Frete grátis</option>
          </select>
        </label>
        {cupom.discount_type !== 'free_shipping' && (
          <label>
            Valor
            <input type="number" min="0.01" step="0.01" value={cupom.discount_value} onChange={(e) => setCupom({ ...cupom, discount_value: e.target.value })} />
          </label>
        )}
        <label>
          Validade (dias)
          <input type="number" min="1" value={cupom.days} onChange={(e) => setCupom({ ...cupom, days: e.target.value })} />
        </label>
        <button type="submit" className="secundario">
          Criar e enviar
        </button>
      </form>
      <Mensagem tipo="sucesso" texto={mensagem} />
      <Mensagem texto={erro} />
    </section>
  );
}
