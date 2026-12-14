import { FormEvent, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { ListaAvaliacoes, NotaMedia } from '../components/Avaliacoes';
import Mensagem from '../components/Mensagem';
import { useAuth } from '../contexts/AuthContext';
import { useCart } from '../contexts/CartContext';
import { cartApi, catalogApi, formatarPreco } from '../services/api';
import { Category, Product } from '../types';

export default function Vitrine() {
  const { user } = useAuth();
  const { setCart } = useCart();
  const navigate = useNavigate();
  const [produtos, setProdutos] = useState<Product[]>([]);
  const [categorias, setCategorias] = useState<Category[]>([]);
  const [busca, setBusca] = useState('');
  const [categoria, setCategoria] = useState('');
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const carregar = (filtros: { search?: string; category?: string } = {}) => {
    setCarregando(true);
    catalogApi
      .products(filtros)
      .then((dados) => setProdutos(dados.results))
      .catch((e) => setErro(e.message))
      .finally(() => setCarregando(false));
  };

  useEffect(() => {
    carregar();
    catalogApi
      .categories()
      .then((dados) => setCategorias(dados.results))
      .catch(() => setCategorias([]));
  }, []);

  const filtrar = (evento: FormEvent) => {
    evento.preventDefault();
    carregar({ search: busca, category: categoria });
  };

  const adicionar = async (produto: Product) => {
    if (!user) {
      navigate('/login', { state: { voltarPara: '/' } });
      return;
    }
    setErro(null);
    try {
      setCart(await cartApi.add(produto.id));
      setAviso(`"${produto.name}" foi adicionado ao carrinho.`);
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <section>
      <h1>Produtos</h1>
      <form className="filtros" onSubmit={filtrar}>
        <input placeholder="Buscar produto..." value={busca} onChange={(e) => setBusca(e.target.value)} />
        <select value={categoria} onChange={(e) => setCategoria(e.target.value)} aria-label="Categoria">
          <option value="">Todas as categorias</option>
          {categorias.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <button type="submit">Filtrar</button>
      </form>

      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={aviso} />

      {carregando ? (
        <p>Carregando...</p>
      ) : produtos.length === 0 ? (
        <p>Nenhum produto encontrado.</p>
      ) : (
        <div className="grade">
          {produtos.map((produto) => {
            const imagem = produto.primary_image;
            const esgotado = produto.available_stock <= 0;
            return (
              <article key={produto.id} className="cartao">
                {imagem ? (
                  <img src={imagem} alt={produto.name} />
                ) : (
                  <div className="sem-imagem">Sem imagem</div>
                )}
                <h2>{produto.name}</h2>
                {produto.category_name && <span className="etiqueta">{produto.category_name}</span>}
                {produto.short_description && <p>{produto.short_description}</p>}
                <NotaMedia media={produto.rating_average ?? null} total={produto.rating_count ?? 0} />
                {(() => {
                  // Campanha ativa (RF072): o servidor já manda o preço com desconto na variação
                  const v = produto.variants[0];
                  const promocao = v && v.base_price && Number(v.final_price) < Number(v.base_price);
                  return promocao ? (
                    <div className="preco-promocao">
                      <span className="selo">{v.campaign_name}</span>
                      <s>{formatarPreco(v.base_price as string)}</s>
                      <strong className="preco">{formatarPreco(v.final_price)}</strong>
                    </div>
                  ) : (
                    <strong className="preco">{formatarPreco(v ? v.final_price : produto.price)}</strong>
                  );
                })()}
                <button type="button" disabled={esgotado} onClick={() => adicionar(produto)}>
                  {esgotado ? 'Esgotado' : 'Adicionar ao carrinho'}
                </button>
                {(produto.rating_count ?? 0) > 0 && (
                  <details className="ver-avaliacoes">
                    <summary>Ver avaliações</summary>
                    <ListaAvaliacoes produtoId={produto.id} />
                  </details>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
