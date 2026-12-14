// RF031: exportar em PDF usando o "Salvar como PDF" do próprio navegador.
// A folha de estilo de impressão (@media print, em App.css) esconde menus, abas, botões e
// formulários, deixando só o relatório. Sem biblioteca de PDF no servidor.
export default function BotaoImprimir({ titulo }: { titulo: string }) {
  const imprimir = () => {
    const anterior = document.title;
    document.title = titulo; // vira o nome sugerido do arquivo PDF
    window.print();
    document.title = anterior;
  };
  return (
    <button type="button" className="secundario nao-imprimir" onClick={imprimir}>
      Imprimir / salvar PDF
    </button>
  );
}
