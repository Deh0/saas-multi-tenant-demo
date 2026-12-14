import { Component, ErrorInfo, ReactNode } from 'react';

// Se algum componente quebrar (erro de JavaScript), o React desmontaria a página inteira e o
// cliente veria uma tela branca. A barreira mostra uma mensagem amigável e um jeito de continuar.
// (Precisa ser um componente de classe: é a única forma de capturar erros de renderização no React.)
export default class BarreiraDeErro extends Component<{ children: ReactNode }, { erro: boolean }> {
  state = { erro: false };

  static getDerivedStateFromError() {
    return { erro: true };
  }

  componentDidCatch(erro: Error, info: ErrorInfo) {
    // Fica no console do navegador para quem estiver investigando (não mostramos detalhes técnicos)
    console.error('Erro na página:', erro, info.componentStack);
  }

  render() {
    if (!this.state.erro) return this.props.children;
    return (
      <section className="formulario" role="alert">
        <h1>Algo deu errado nesta página</h1>
        <p>Já pode tentar de novo: seus dados e o seu carrinho continuam salvos.</p>
        <button type="button" onClick={() => window.location.reload()}>
          Recarregar a página
        </button>{' '}
        <a href="/">Voltar ao início</a>
      </section>
    );
  }
}
