import { FormEvent, useEffect, useState } from 'react';

import { reviewsApi } from '../services/api';
import { PublicReview } from '../types';
import Mensagem from './Mensagem';

// Estrelas em texto: o leitor de tela recebe a nota por extenso (aria-label), não "★★★★☆".
export function Estrelas({ nota }: { nota: number }) {
  const cheias = Math.round(nota);
  return (
    <span className="estrelas" role="img" aria-label={`${nota.toLocaleString('pt-BR')} de 5 estrelas`}>
      {'★'.repeat(cheias)}
      <span className="estrelas-vazias">{'★'.repeat(5 - cheias)}</span>
    </span>
  );
}

export function NotaMedia({ media, total }: { media: number | null; total: number }) {
  if (!media || total === 0) return null;
  return (
    <span className="nota-media">
      <Estrelas nota={media} /> {media.toLocaleString('pt-BR', { maximumFractionDigits: 1 })} ({total}{' '}
      {total === 1 ? 'avaliação' : 'avaliações'})
    </span>
  );
}

// Avaliações publicadas de um produto (carregadas só quando o cliente abre)
export function ListaAvaliacoes({ produtoId }: { produtoId: number }) {
  const [avaliacoes, setAvaliacoes] = useState<PublicReview[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    reviewsApi
      .doProduto(produtoId)
      .then((dados) => setAvaliacoes(dados.results))
      .catch((e) => setErro((e as Error).message));
  }, [produtoId]);

  if (erro) return <Mensagem texto={erro} />;
  if (!avaliacoes) return <p>Carregando...</p>;
  if (avaliacoes.length === 0) return <p>Ainda não há avaliações publicadas.</p>;
  return (
    <ul className="avaliacoes">
      {avaliacoes.map((a) => (
        <li key={a.id}>
          <Estrelas nota={a.rating} /> <strong>{a.title}</strong>
          {a.comment && <p>{a.comment}</p>}
          <small>
            {a.author} · {new Date(a.created_at).toLocaleDateString('pt-BR')}
          </small>
          {a.store_reply && <p className="resposta-loja">Resposta da loja: {a.store_reply}</p>}
        </li>
      ))}
    </ul>
  );
}

// Formulário de quem recebeu o produto (em "Meus pedidos")
export function FormAvaliacao({ produtoId, aoTerminar }: { produtoId: number; aoTerminar: () => void }) {
  const [nota, setNota] = useState(5);
  const [titulo, setTitulo] = useState('');
  const [comentario, setComentario] = useState('');
  const [erro, setErro] = useState<string | null>(null);
  const [enviada, setEnviada] = useState(false);

  const enviar = async (evento: FormEvent) => {
    evento.preventDefault();
    setErro(null);
    try {
      await reviewsApi.avaliar({ product: produtoId, rating: nota, title: titulo, comment: comentario });
      setEnviada(true);
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  if (enviada) {
    return (
      <div>
        <Mensagem tipo="sucesso" texto="Obrigado! Sua avaliação aparece na loja depois da moderação." />
        <button type="button" className="link" onClick={aoTerminar}>
          Fechar
        </button>
      </div>
    );
  }
  return (
    <form className="form-avaliacao" onSubmit={enviar}>
      <label>
        Nota
        <select value={nota} onChange={(e) => setNota(Number(e.target.value))}>
          {[5, 4, 3, 2, 1].map((n) => (
            <option key={n} value={n}>
              {'★'.repeat(n)} ({n})
            </option>
          ))}
        </select>
      </label>
      <label>
        Título (opcional)
        <input maxLength={100} value={titulo} onChange={(e) => setTitulo(e.target.value)} />
      </label>
      <label>
        Comentário
        <textarea maxLength={2000} rows={3} value={comentario} onChange={(e) => setComentario(e.target.value)} />
      </label>
      <small>Não escreva dados pessoais (telefone, endereço): a avaliação fica pública.</small>
      <Mensagem texto={erro} />
      <div className="acoes">
        <button type="submit">Enviar avaliação</button>
        <button type="button" className="link" onClick={aoTerminar}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
