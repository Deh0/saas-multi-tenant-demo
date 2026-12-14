import { ChangeEvent, useCallback, useEffect, useState } from 'react';

import Mensagem from '../../components/Mensagem';
import { catalogApi, FotoProduto } from '../../services/api';
import { Product } from '../../types';

// Fotos do produto: a primeira enviada vira a principal (a que aparece na vitrine).
// O servidor recusa o que não for imagem, reduz para até 2000 px e remove os metadados
// (inclusive a localização GPS que fotos de celular carregam).
export default function Fotos({ produto, aoFechar }: { produto: Product; aoFechar: () => void }) {
  const [fotos, setFotos] = useState<FotoProduto[]>([]);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const carregar = useCallback(() => {
    catalogApi
      .fotos(produto.id)
      .then((d) => setFotos(d.results))
      .catch((e) => setErro((e as Error).message));
  }, [produto.id]);
  useEffect(carregar, [carregar]);

  const enviar = async (e: ChangeEvent<HTMLInputElement>) => {
    const arquivos = Array.from(e.target.files ?? []);
    e.target.value = '';
    setErro(null);
    setEnviando(true);
    try {
      for (const arquivo of arquivos) await catalogApi.enviarFoto(produto.slug, arquivo);
    } catch (err) {
      setErro((err as Error).message);
    } finally {
      setEnviando(false);
      carregar();
    }
  };

  const acao = (fn: () => Promise<unknown>) =>
    fn()
      .then(carregar)
      .catch((e) => setErro((e as Error).message));

  return (
    <section className="caixa-gestao">
      <h2>Fotos: {produto.name}</h2>
      <Mensagem texto={erro} />
      <div className="galeria">
        {fotos.map((f) => (
          <figure key={f.id} className={f.is_primary ? 'principal' : ''}>
            <img src={f.image_url} alt={f.alt_text ?? produto.name} />
            <figcaption>
              {f.is_primary ? (
                <span className="selo">Principal</span>
              ) : (
                <button type="button" className="link" onClick={() => acao(() => catalogApi.tornarPrincipal(f.id))}>
                  Tornar principal
                </button>
              )}
              <button
                type="button"
                className="link"
                onClick={() => window.confirm('Excluir esta foto?') && acao(() => catalogApi.excluirFoto(f.id))}
              >
                Excluir
              </button>
            </figcaption>
          </figure>
        ))}
        {fotos.length === 0 && <p className="detalhe">Nenhuma foto ainda.</p>}
      </div>
      <label className="enviar-fotos">
        {enviando ? 'Enviando...' : 'Adicionar fotos (JPG, PNG ou WebP, até 8 MB)'}
        <input type="file" accept="image/jpeg,image/png,image/webp,image/gif" multiple disabled={enviando} onChange={enviar} />
      </label>
      <button type="button" className="link" onClick={aoFechar}>
        Fechar
      </button>
    </section>
  );
}
