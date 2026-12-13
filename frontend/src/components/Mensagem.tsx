// Caixa simples para mensagens de erro ou sucesso.
export default function Mensagem({ tipo = 'erro', texto }: { tipo?: 'erro' | 'sucesso'; texto: string | null }) {
  if (!texto) return null;
  return (
    <p className={`mensagem ${tipo}`} role={tipo === 'erro' ? 'alert' : 'status'}>
      {texto}
    </p>
  );
}
