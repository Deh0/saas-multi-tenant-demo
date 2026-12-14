import { useState } from 'react';

import { formatarPreco } from '../services/api';

// Faturamento ao longo do tempo (RF039/RF040): uma série só, em barras.
// Regras de visualização seguidas: cor validada (contraste e croma), barras finas (<= 24px)
// com ponta arredondada de 4px e base reta, grade discreta, rótulo direto só no maior valor,
// dica ao passar o mouse e a mesma informação em tabela (acessível sem o gráfico).

const COR_SERIE = '#257de0';
const ALTURA = 220;
const MARGEM = { topo: 22, direita: 8, base: 26, esquerda: 64 };

interface Ponto {
  data: string;
  receita: string;
  pedidos: number;
}

function rotuloData(iso: string, mensal: boolean) {
  const [ano, mes, dia] = iso.split('-');
  return mensal ? `${mes}/${ano.slice(2)}` : `${dia}/${mes}`;
}

function compacto(valor: number) {
  if (valor >= 1000) return `R$ ${(valor / 1000).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} mil`;
  return `R$ ${valor.toLocaleString('pt-BR', { maximumFractionDigits: 0 })}`;
}

// "Teto" redondo para o eixo (ex.: 1.234 -> 1.500), para a grade ter números limpos
function tetoRedondo(maximo: number) {
  if (maximo <= 0) return 100;
  const ordem = 10 ** Math.floor(Math.log10(maximo));
  const passo = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((m) => m * ordem >= maximo) ?? 10;
  return passo * ordem;
}

export default function GraficoVendas({ pontos, mensal }: { pontos: Ponto[]; mensal: boolean }) {
  const [ativo, setAtivo] = useState<number | null>(null);
  const largura = 760;
  const valores = pontos.map((p) => Number(p.receita));
  const teto = tetoRedondo(Math.max(...valores, 0));
  const areaX = largura - MARGEM.esquerda - MARGEM.direita;
  const areaY = ALTURA - MARGEM.topo - MARGEM.base;
  const faixa = areaX / Math.max(pontos.length, 1);
  const espessura = Math.min(24, Math.max(faixa - 2, 1)); // 2px de respiro entre barras
  const y = (v: number) => MARGEM.topo + areaY - (v / teto) * areaY;
  const iMaior = valores.indexOf(Math.max(...valores));
  const marcasX = pontos.length <= 1 ? [0] : [0, Math.floor((pontos.length - 1) / 2), pontos.length - 1];
  const total = valores.reduce((s, v) => s + v, 0);

  if (pontos.length === 0) return null;

  return (
    <figure className="grafico-vendas">
      <figcaption>
        Faturamento {mensal ? 'por mês' : 'por dia'} · total {formatarPreco(total)}
      </figcaption>
      <div className="grafico-area">
        <svg viewBox={`0 0 ${largura} ${ALTURA}`} role="img" aria-label={`Gráfico de faturamento ${mensal ? 'mensal' : 'diário'}. A tabela abaixo traz os mesmos dados.`}>
          {/* grade e eixo Y discretos */}
          {[0, 0.5, 1].map((f) => (
            <g key={f}>
              <line x1={MARGEM.esquerda} x2={largura - MARGEM.direita} y1={y(teto * f)} y2={y(teto * f)} className="grade" />
              <text x={MARGEM.esquerda - 8} y={y(teto * f) + 4} textAnchor="end" className="eixo">
                {compacto(teto * f)}
              </text>
            </g>
          ))}
          {pontos.map((p, i) => {
            const v = Number(p.receita);
            const x = MARGEM.esquerda + i * faixa + (faixa - espessura) / 2;
            const topo = y(v);
            const base = y(0);
            const altura = base - topo;
            const r = Math.min(4, espessura / 2, altura);
            // ponta arredondada em cima, base reta (a barra "nasce" da linha de base)
            const caminho =
              altura > 0
                ? `M${x},${base} V${topo + r} Q${x},${topo} ${x + r},${topo} H${x + espessura - r} Q${x + espessura},${topo} ${x + espessura},${topo + r} V${base} Z`
                : '';
            return (
              <g key={p.data} onMouseEnter={() => setAtivo(i)} onMouseLeave={() => setAtivo(null)}>
                {/* área de toque maior que a barra: a coluna inteira */}
                <rect x={MARGEM.esquerda + i * faixa} y={MARGEM.topo} width={faixa} height={areaY} fill="transparent" />
                {caminho && <path d={caminho} fill={COR_SERIE} opacity={ativo === null || ativo === i ? 1 : 0.45} />}
                {i === iMaior && v > 0 && (
                  <text x={x + espessura / 2} y={topo - 6} textAnchor="middle" className="rotulo-direto">
                    {compacto(v)}
                  </text>
                )}
              </g>
            );
          })}
          <line x1={MARGEM.esquerda} x2={largura - MARGEM.direita} y1={y(0)} y2={y(0)} className="base" />
          {marcasX.map((i) => (
            <text key={i} x={MARGEM.esquerda + i * faixa + faixa / 2} y={ALTURA - 6} textAnchor="middle" className="eixo">
              {rotuloData(pontos[i].data, mensal)}
            </text>
          ))}
        </svg>
        {ativo !== null && (
          <div className="dica" style={{ left: `${((MARGEM.esquerda + ativo * faixa + faixa / 2) / largura) * 100}%` }} role="status">
            <strong>{mensal ? rotuloData(pontos[ativo].data, true) : pontos[ativo].data.split('-').reverse().join('/')}</strong>
            <span>{formatarPreco(pontos[ativo].receita)}</span>
            <span>{pontos[ativo].pedidos} pedido(s)</span>
          </div>
        )}
      </div>
      <details>
        <summary>Ver como tabela</summary>
        <table className="tabela">
          <thead>
            <tr>
              <th>{mensal ? 'Mês' : 'Dia'}</th>
              <th className="numero">Pedidos</th>
              <th className="numero">Faturamento</th>
            </tr>
          </thead>
          <tbody>
            {pontos.map((p) => (
              <tr key={p.data}>
                <td>{mensal ? rotuloData(p.data, true) : p.data.split('-').reverse().join('/')}</td>
                <td className="numero">{p.pedidos}</td>
                <td className="numero">{formatarPreco(p.receita)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
