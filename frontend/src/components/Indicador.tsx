import { ReactNode } from 'react';

// Indicador do painel (stat tile): rótulo, valor em destaque e um complemento opcional.
export default function Indicador({ rotulo, valor, children }: { rotulo: string; valor: string; children?: ReactNode }) {
  return (
    <div className="indicador">
      <span className="rotulo">{rotulo}</span>
      <strong className="valor">{valor}</strong>
      {children}
    </div>
  );
}
