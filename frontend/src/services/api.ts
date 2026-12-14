// Comunicação com a API REST do Django.
//
// Multi-tenant: a loja é identificada pelo DOMÍNIO acessado. Por isso, por padrão,
// a API é chamada no mesmo host em que o site está aberto:
//   - desenvolvimento: site em http://lojax.localhost:3000 -> API em http://lojax.localhost:8000
//   - produção (nginx): site e API no mesmo domínio -> defina REACT_APP_API_URL="" (vazio)
// Também é possível fixar a URL no arquivo frontend/.env: REACT_APP_API_URL=http://lojax.localhost:8000

import {
  Address,
  Cart,
  Category,
  Campanha,
  Cargo,
  Chamado,
  Devolucao,
  CategoriaFinanceira,
  Funcionario,
  Notificacao,
  NotaFiscalGestao,
  OrdemProducao,
  PagamentoGestao,
  ClienteResumo,
  IndicadoresClientes,
  PerfilCliente,
  Compra,
  Fornecedor,
  FornecedorDetalhe,
  StatusCompra,
  SugestaoCompra,
  FluxoDeCaixa,
  Lancamento,
  CheckoutConfig,
  Coupon,
  CouponPreview,
  Invoice,
  Order,
  Paginated,
  Payment,
  Product,
  Shipping,
  ShippingOption,
  Stock,
  PublicReview,
  SalesSummary,
  StaffReview,
  StoreInfo,
  StoreSettings,
  User,
} from '../types';

export interface FotoProduto {
  id: number;
  product: number;
  image_url: string;
  alt_text: string | null;
  is_primary: boolean;
  position: number;
}

export const API_URL =
  process.env.REACT_APP_API_URL ?? `${window.location.protocol}//${window.location.hostname}:8000`;

// ------------------------------------------------------------------ tokens JWT
// Guardamos os tokens no localStorage, por simplicidade no MVP.
// Obs.: em produção, considere cookies httpOnly, que ficam protegidos contra XSS.

const ACCESS_KEY = 'access_token';
const REFRESH_KEY = 'refresh_token';

export const tokens = {
  get access() {
    return localStorage.getItem(ACCESS_KEY);
  },
  get refresh() {
    return localStorage.getItem(REFRESH_KEY);
  },
  save(access: string, refresh?: string) {
    localStorage.setItem(ACCESS_KEY, access);
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear() {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

// ------------------------------------------------------------------ requisições

export class ApiError extends Error {
  constructor(
    public status: number,
    public data: unknown,
  ) {
    super(ApiError.mensagem(data) || `Erro ${status}`);
  }

  // Transforma a resposta de erro do Django REST Framework em uma mensagem legível.
  // Ex.: {"detail": "..."} ou {"password": ["Esta senha é muito curta."]}
  static mensagem(data: unknown): string {
    if (!data || typeof data !== 'object') return '';
    const obj = data as Record<string, unknown>;
    if (typeof obj.detail === 'string') return obj.detail;
    return Object.entries(obj)
      .map(([campo, erros]) => `${campo}: ${Array.isArray(erros) ? erros.join(' ') : String(erros)}`)
      .join('\n');
  }
}

// O refresh é rotativo: cada renovação devolve um refresh NOVO e o servidor revoga o antigo.
// Por isso, se várias requisições descobrirem ao mesmo tempo que o access venceu, todas
// esperam UMA única renovação (senão a segunda usaria um refresh já revogado e deslogaria).
let renovacaoEmAndamento: Promise<boolean> | null = null;

function renovarToken(): Promise<boolean> {
  if (!renovacaoEmAndamento) {
    renovacaoEmAndamento = executarRenovacao().finally(() => {
      renovacaoEmAndamento = null;
    });
  }
  return renovacaoEmAndamento;
}

async function executarRenovacao(): Promise<boolean> {
  const refresh = tokens.refresh;
  if (!refresh) return false;
  const resposta = await fetch(`${API_URL}/api/v1/auth/token/refresh/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh }),
  });
  if (!resposta.ok) {
    tokens.clear();
    return false;
  }
  const dados = await resposta.json();
  tokens.save(dados.access, dados.refresh);
  return true;
}

export async function request<T>(caminho: string, opcoes: RequestInit = {}, tentarRenovar = true): Promise<T> {
  const headers = new Headers(opcoes.headers);
  // FormData (envio de arquivo): o navegador define o Content-Type com o "boundary" sozinho
  if (opcoes.body && !(opcoes.body instanceof FormData)) headers.set('Content-Type', 'application/json');
  // O token vai em X-Access-Token (e não em Authorization), porque no modo privado o
  // navegador usa o Authorization para a senha do site. Veja SIMPLE_JWT no backend.
  if (tokens.access) headers.set('X-Access-Token', `Bearer ${tokens.access}`);

  const resposta = await fetch(`${API_URL}${caminho}`, { ...opcoes, headers });

  // O access token dura pouco (15 min). Se expirou, renovamos com o refresh e repetimos.
  if (resposta.status === 401 && tentarRenovar && tokens.refresh) {
    if (await renovarToken()) return request<T>(caminho, opcoes, false);
  }

  const texto = await resposta.text();
  let dados: unknown = null;
  try {
    dados = texto ? JSON.parse(texto) : null;
  } catch {
    // A API sempre responde em JSON. Se veio outra coisa (ex.: uma página HTML de erro),
    // normalmente o endereço não corresponde a nenhuma loja ou o servidor está fora do ar.
    throw new ApiError(resposta.status, {
      detail:
        resposta.status === 404
          ? 'Loja não encontrada neste endereço. Confira se você abriu o site pelo domínio da loja (ex.: lojax.localhost:3000).'
          : `O servidor respondeu de forma inesperada (erro ${resposta.status}). Tente novamente em instantes.`,
    });
  }
  if (!resposta.ok) throw new ApiError(resposta.status, dados);
  return dados as T;
}

// Baixa um arquivo da API (ex.: planilha CSV). Um link <a href> simples não serve porque
// a API exige o token no cabeçalho; por isso buscamos o arquivo e salvamos pelo navegador.
export async function baixarArquivo(caminho: string, nomeDoArquivo: string, tentarRenovar = true): Promise<void> {
  const headers = new Headers();
  if (tokens.access) headers.set('X-Access-Token', `Bearer ${tokens.access}`);
  const resposta = await fetch(`${API_URL}${caminho}`, { headers });
  if (resposta.status === 401 && tentarRenovar && tokens.refresh && (await renovarToken())) {
    return baixarArquivo(caminho, nomeDoArquivo, false);
  }
  if (!resposta.ok) throw new ApiError(resposta.status, await resposta.json().catch(() => null));
  const url = URL.createObjectURL(await resposta.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = nomeDoArquivo;
  link.click();
  URL.revokeObjectURL(url);
}

const post = <T>(caminho: string, corpo?: unknown) =>
  request<T>(caminho, { method: 'POST', body: corpo === undefined ? undefined : JSON.stringify(corpo) });
const patch = <T>(caminho: string, corpo: unknown) =>
  request<T>(caminho, { method: 'PATCH', body: JSON.stringify(corpo) });
const del = <T>(caminho: string) => request<T>(caminho, { method: 'DELETE' });

function query(params: Record<string, string | number | undefined>) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([chave, valor]) => {
    if (valor !== undefined && valor !== '') qs.set(chave, String(valor));
  });
  const texto = qs.toString();
  return texto ? `?${texto}` : '';
}

// ------------------------------------------------------------------ endpoints

export const authApi = {
  async login(email: string, password: string, otp?: string) {
    const dados = await post<{ access: string; refresh: string }>('/api/v1/auth/token/', { email, password, otp });
    tokens.save(dados.access, dados.refresh);
  },
  register: (dados: {
    email: string;
    password: string;
    name: string;
    surname: string;
    cpf: string;
    accept_terms: boolean;
    accept_marketing: boolean;
  }) => post<User>('/api/v1/auth/register/', dados),
  // LGPD: corrigir dados, preferências de privacidade, exportar e excluir a conta
  updateMe: (dados: Partial<Pick<User, 'name' | 'surname' | 'phone_number' | 'date_of_birth'>>) =>
    patch<User>('/api/v1/auth/me/', dados),
  privacy: () => request<{ marketing: boolean }>('/api/v1/auth/me/privacy/'),
  setMarketing: (marketing: boolean) => patch<{ marketing: boolean }>('/api/v1/auth/me/privacy/', { marketing }),
  exportMyData: () => request<unknown>('/api/v1/auth/me/export/'),
  deleteAccount: (password: string) => post<void>('/api/v1/auth/me/delete/', { password }),
  me: () => request<User>('/api/v1/auth/me/'),
  // Verificação em duas etapas (app autenticador)
  setup2fa: () => post<{ secret: string; otpauth_url: string }>('/api/v1/auth/2fa/setup/'),
  enable2fa: (password: string, code: string) =>
    post<{ detail: string }>('/api/v1/auth/2fa/enable/', { password, code }),
  disable2fa: (password: string, code: string) =>
    post<{ detail: string }>('/api/v1/auth/2fa/disable/', { password, code }),
  confirmarEmail: (token: string) => post<{ detail: string }>('/api/v1/auth/verify-email/', { token }),
  reenviarConfirmacao: () => post<{ detail: string }>('/api/v1/auth/verify-email/resend/'),
  // Recuperação de senha: a resposta é sempre a mesma, exista a conta ou não
  pedirRedefinicao: (email: string) => post<{ detail: string }>('/api/v1/auth/password-reset/', { email }),
  redefinirSenha: (uid: string, token: string, new_password: string) =>
    post<{ detail: string }>('/api/v1/auth/password-reset/confirm/', { uid, token, new_password }),
  trocarSenha: (current_password: string, new_password: string) =>
    post<{ detail: string }>('/api/v1/auth/password-change/', { current_password, new_password }),
  // Revoga o refresh no servidor; os tokens locais são apagados mesmo se a rede falhar.
  async logout() {
    const refresh = tokens.refresh;
    tokens.clear();
    if (refresh) await post('/api/v1/auth/logout/', { refresh }).catch(() => undefined);
  },
};

export const storeApi = {
  get: () => request<StoreInfo>('/api/v1/store/'),
  update: (dados: Partial<StoreInfo>) => patch<StoreInfo>('/api/v1/store/', dados),
  // O servidor valida a imagem, regrava em WebP e devolve a loja com o logo_url novo.
  enviarLogo: (arquivo: File) => {
    const dados = new FormData();
    dados.append('image', arquivo);
    return request<StoreInfo>('/api/v1/store/logo/', { method: 'POST', body: dados });
  },
};

export const reviewsApi = {
  doProduto: (produtoId: number) =>
    request<{ summary: { average: number | null; count: number }; results: PublicReview[] }>(
      `/api/v1/reviews/${query({ product: produtoId })}`,
    ),
  avaliar: (dados: { product: number; rating: number; title: string; comment: string }) =>
    post<StaffReview>('/api/v1/reviews/', dados),
  minhas: () => request<StaffReview[]>('/api/v1/reviews/mine/'),
  moderacao: (status = 'pending') => request<StaffReview[]>(`/api/v1/reviews/moderation/${query({ status })}`),
  moderar: (id: number, status: 'approved' | 'rejected', store_reply = '') =>
    post<StaffReview>(`/api/v1/reviews/${id}/moderate/`, { status, store_reply }),
};

// ------------------------------------------------------------------ ERP: financeiro
export const financeApi = {
  categorias: () => request<CategoriaFinanceira[]>('/api/v1/finance/categories/'),
  criarCategoria: (dados: Pick<CategoriaFinanceira, 'name' | 'kind'>) =>
    post<CategoriaFinanceira>('/api/v1/finance/categories/', dados),
  lancamentos: (params: { start?: string; end?: string; kind?: string; status?: string } = {}) =>
    request<Paginated<Lancamento>>(`/api/v1/finance/entries/${query(params)}`),
  criar: (dados: Partial<Lancamento>) => post<Lancamento>('/api/v1/finance/entries/', dados),
  pagar: (id: number) => post<Lancamento>(`/api/v1/finance/entries/${id}/pay/`),
  excluir: (id: number) => del<void>(`/api/v1/finance/entries/${id}/`),
  fluxo: (start: string, end: string) => request<FluxoDeCaixa>(`/api/v1/finance/cashflow/${query({ start, end })}`),
  proximas: () => request<Lancamento[]>('/api/v1/finance/upcoming/'),
  meta: (mes: string) => request<{ month: string; amount: string | null }>(`/api/v1/finance/goal/?month=${mes}`),
  definirMeta: (mes: string, amount: string) =>
    request<{ month: string; amount: string }>('/api/v1/finance/goal/', {
      method: 'PUT',
      body: JSON.stringify({ month: mes, amount }),
    }),
  exportar: (start: string, end: string) =>
    baixarArquivo(`/api/v1/finance/export/${query({ start, end })}`, `financeiro-${start}-a-${end}.csv`),
};

// ------------------------------------------------------------------ ERP: fornecedores e compras
export const purchasesApi = {
  fornecedores: () => request<Paginated<Fornecedor>>('/api/v1/purchases/suppliers/'),
  fornecedor: (id: number) => request<FornecedorDetalhe>(`/api/v1/purchases/suppliers/${id}/`),
  criarFornecedor: (dados: Partial<Fornecedor>) => post<Fornecedor>('/api/v1/purchases/suppliers/', dados),
  vincularProduto: (id: number, dados: { product: number; unit_cost?: string; is_primary?: boolean }) =>
    post<Fornecedor>(`/api/v1/purchases/suppliers/${id}/products/`, dados),
  compras: () => request<Paginated<Compra>>('/api/v1/purchases/orders/'),
  solicitar: (dados: { supplier: number; items: { variant: number; quantity: number; unit_cost?: string }[]; notes?: string }) =>
    post<Compra>('/api/v1/purchases/orders/', dados),
  avancar: (id: number, status: StatusCompra, received?: Record<string, number>) =>
    post<Compra>(`/api/v1/purchases/orders/${id}/advance/`, { status, received }),
  alertas: () => request<Compra[]>('/api/v1/purchases/alerts/'),
  sugestoes: () => request<SugestaoCompra[]>('/api/v1/purchases/suggestions/'),
};

// ------------------------------------------------------------------ ERP: clientes
export const customersApi = {
  listar: (params: { search?: string; recurring?: string; page?: number } = {}) =>
    request<Paginated<ClienteResumo>>(`/api/v1/customers/${query(params)}`),
  indicadores: (dias: number) => request<IndicadoresClientes>(`/api/v1/customers/indicators/?days=${dias}`),
  perfil: (id: number) => request<PerfilCliente>(`/api/v1/customers/${id}/`),
  revelarCpf: (id: number) => post<{ cpf: string }>(`/api/v1/customers/${id}/reveal-cpf/`),
  cupom: (id: number, dados: { discount_type: string; discount_value: string; days: number }) =>
    post<{ code: string; end_date: string }>(`/api/v1/customers/${id}/coupon/`, dados),
  configurar: (dados: { pedidos_minimos: number; dias: number }) =>
    patch<{ pedidos_minimos: number; dias: number }>('/api/v1/customers/settings/', dados),
};

// ------------------------------------------------------------------ ERP: funcionários (só o dono)
export const staffApi = {
  modulos: () => request<{ id: string; nome: string }[]>('/api/v1/staff/modules/'),
  cargos: () => request<Cargo[]>('/api/v1/staff/roles/'),
  criarCargo: (dados: { name: string; permissions: string[] }) => post<Cargo>('/api/v1/staff/roles/', dados),
  alterarCargo: (id: number, dados: Partial<Cargo>) => patch<Cargo>(`/api/v1/staff/roles/${id}/`, dados),
  excluirCargo: (id: number, confirmar = false) => del<void>(`/api/v1/staff/roles/${id}/${confirmar ? '?confirm=1' : ''}`),
  funcionarios: (status: 'active' | 'inactive' = 'active') =>
    request<Paginated<Funcionario>>(`/api/v1/staff/employees/?status=${status}`),
  funcionario: (id: number) => request<Funcionario>(`/api/v1/staff/employees/${id}/`),
  cadastrar: (dados: Record<string, unknown>) => post<Funcionario>('/api/v1/staff/employees/', dados),
  alterar: (id: number, dados: Partial<Funcionario>) => patch<Funcionario>(`/api/v1/staff/employees/${id}/`, dados),
  desativar: (id: number) => post<Funcionario>(`/api/v1/staff/employees/${id}/deactivate/`),
  reativar: (id: number) => post<Funcionario>(`/api/v1/staff/employees/${id}/reactivate/`),
  novaSenha: (id: number) => post<{ senha_provisoria: string }>(`/api/v1/staff/employees/${id}/reset-password/`),
  indicadores: (dias: number) =>
    request<{ ativos: number; desativados: number; novos: number; dias: number }>(`/api/v1/staff/indicators/?days=${dias}`),
};

// ------------------------------------------------------------------ ERP: notificações internas
export const notificationsApi = {
  listar: (soNaoLidas = false) => request<Paginated<Notificacao>>(`/api/v1/notifications/${soNaoLidas ? '?unread=1' : ''}`),
  contar: () => request<{ unread: number }>('/api/v1/notifications/count/'),
  ler: (id: number) => post<Notificacao>(`/api/v1/notifications/${id}/read/`),
  naoLida: (id: number) => post<Notificacao>(`/api/v1/notifications/${id}/unread/`),
  lerTodas: () => post<{ marcadas: number }>('/api/v1/notifications/read-all/'),
  excluir: (id: number) => del<void>(`/api/v1/notifications/${id}/`),
};

// ------------------------------------------------------------------ ERP: produção
export const productionApi = {
  ordens: (status = 'open') => request<Paginated<OrdemProducao>>(`/api/v1/production/orders/?status=${status}`),
  criar: (dados: Record<string, unknown>) => post<OrdemProducao>('/api/v1/production/orders/', dados),
  iniciar: (id: number) => post<OrdemProducao>(`/api/v1/production/orders/${id}/start/`),
  concluir: (id: number, produced_quantity: number) =>
    post<OrdemProducao>(`/api/v1/production/orders/${id}/finish/`, { produced_quantity }),
  cancelar: (id: number) => post<OrdemProducao>(`/api/v1/production/orders/${id}/cancel/`),
  concluirEtapa: (id: number) => post<unknown>(`/api/v1/production/stages/${id}/done/`),
  indicadores: (dias: number) =>
    request<{ dias: number; em_andamento: number; atrasadas: number; concluidas: number; pecas_produzidas: number }>(
      `/api/v1/production/indicators/?days=${dias}`,
    ),
  equipe: () => request<{ id: number; nome: string }[]>('/api/v1/production/team/'),
  tempos: () => request<{ product: number; product_name: string; days: number }[]>('/api/v1/production/times/'),
  definirTempo: (product: number, days: number) =>
    request<unknown>('/api/v1/production/times/', { method: 'PUT', body: JSON.stringify({ product, days }) }),
};

// ------------------------------------------------------------------ ERP: campanhas (desconto automático)
export const campaignsApi = {
  listar: () => request<Paginated<Campanha>>('/api/v1/campaigns/'),
  detalhe: (id: number) => request<Campanha>(`/api/v1/campaigns/${id}/`),
  criar: (dados: Partial<Campanha>) => post<Campanha>('/api/v1/campaigns/', dados),
  alterar: (id: number, dados: Partial<Campanha>) => patch<Campanha>(`/api/v1/campaigns/${id}/`, dados),
  colecoes: () => request<Paginated<{ id: number; name: string }>>('/api/v1/catalog/collections/'),
};

export const couponsApi = {
  list: () => request<Paginated<Coupon>>('/api/v1/coupons/'),
  create: (dados: Partial<Coupon>) => post<Coupon>('/api/v1/coupons/', dados),
  update: (id: number, dados: Partial<Coupon>) => patch<Coupon>(`/api/v1/coupons/${id}/`, dados),
};

export const catalogApi = {
  products: (params: { search?: string; category?: number | string; page?: number } = {}) =>
    request<Paginated<Product>>(`/api/v1/catalog/products/${query(params)}`),
  createProduct: (dados: Partial<Product>) => post<Product>('/api/v1/catalog/products/', dados),
  // Produtos são buscados e alterados pelo slug (lookup_field da API)
  updateProduct: (slug: string, dados: Partial<Product>) => patch<Product>(`/api/v1/catalog/products/${slug}/`, dados),
  categories: () => request<Paginated<Category>>('/api/v1/catalog/categories/'),
  // Fotos: o servidor valida a imagem e regrava em WebP sem metadados
  fotos: (productId: number) =>
    request<Paginated<FotoProduto>>(`/api/v1/catalog/images/?product=${productId}`),
  enviarFoto: (slug: string, arquivo: File) => {
    const dados = new FormData();
    dados.append('image', arquivo);
    return request<FotoProduto>(`/api/v1/catalog/products/${slug}/upload-image/`, { method: 'POST', body: dados });
  },
  tornarPrincipal: (id: number) => patch<FotoProduto>(`/api/v1/catalog/images/${id}/`, { is_primary: true }),
  excluirFoto: (id: number) => del<void>(`/api/v1/catalog/images/${id}/`),
  createCategory: (name: string) => post<Category>('/api/v1/catalog/categories/', { name }),
};

export const inventoryApi = {
  stocks: () => request<Paginated<Stock>>('/api/v1/inventory/stocks/'),
  move: (dados: { product: number; movement_type: 'entry' | 'exit' | 'adjustment'; quantity: number; reason?: string }) =>
    post<Stock>('/api/v1/inventory/stocks/move/', dados),
};

export const cartApi = {
  get: () => request<Cart>('/api/v1/orders/cart/'),
  add: (product: number, quantity = 1) => post<Cart>('/api/v1/orders/cart/items/', { product, quantity }),
  update: (itemId: number, quantity: number) => patch<Cart>(`/api/v1/orders/cart/items/${itemId}/`, { quantity }),
  remove: (itemId: number) => del<Cart>(`/api/v1/orders/cart/items/${itemId}/`),
  quote: (cep: string) => post<ShippingOption[]>('/api/v1/orders/cart/shipping-quote/', { cep }),
  previewCoupon: (code: string) => post<CouponPreview>('/api/v1/orders/cart/coupon/', { code }),
  checkout: (dados: { address?: Address; shipping_service?: number; coupon?: string } = {}) =>
    post<Order>('/api/v1/orders/cart/checkout/', dados),
};

export const paymentsApi = {
  config: () => request<CheckoutConfig>('/api/v1/payments/config/'),
  // dados: exatamente o que o Card Payment Brick entrega no onSubmit (token do cartão etc.)
  card: (orderId: number, dados: unknown) =>
    post<{ payment: Payment; order: Order }>(`/api/v1/payments/orders/${orderId}/card/`, dados),
  pix: (orderId: number) => post<Payment>(`/api/v1/payments/orders/${orderId}/pix/`),
  status: (orderId: number) => request<Order>(`/api/v1/payments/orders/${orderId}/status/`),
  // Equipe: devolve o dinheiro (Mercado Pago) e cancela o pedido pago
  refund: (orderId: number, devolverAoEstoque: boolean) =>
    post<{ order: Order; warnings: string[] }>(`/api/v1/payments/orders/${orderId}/refund/`, {
      return_to_stock: devolverAoEstoque,
    }),
};

// ------------------------------------------------------------------ ERP: pagamentos e notas (módulo financeiro)
export const paymentsManageApi = {
  listar: (params: { search?: string; status?: string; method?: string; suspicious?: string } = {}) =>
    request<Paginated<PagamentoGestao>>(`/api/v1/payments/manage/${query(params)}`),
  indicadores: (dias = 30) =>
    request<{
      aprovado: string;
      aprovados: number;
      recusados: number;
      taxa_aprovacao: number | null;
      estornado: string;
      pendentes: number;
      suspeitos: number;
      por_forma: { forma: string; total: string; quantidade: number }[];
    }>(`/api/v1/payments/manage/indicators/?days=${dias}`),
  tentativas: (orderId: number) => request<PagamentoGestao[]>(`/api/v1/payments/manage/order/${orderId}/`),
  conciliar: () => post<{ atualizados: number }>('/api/v1/payments/manage/reconcile/'),
  notas: (params: { search?: string; status?: string } = {}) =>
    request<Paginated<NotaFiscalGestao>>(`/api/v1/nfe/invoices/${query(params)}`),
};

// ------------------------------------------------------------------ suporte da plataforma (RF080)
export const supportApi = {
  listar: (search = '') => request<Paginated<Chamado>>(`/api/v1/support/${query({ search: search || undefined })}`),
  detalhe: (id: number) => request<Chamado>(`/api/v1/support/${id}/`),
  abrir: (dados: { subject: string; category: string; text: string }) => post<Chamado>('/api/v1/support/', dados),
  responder: (id: number, text: string) => post<Chamado>(`/api/v1/support/${id}/reply/`, { text }),
  encerrar: (id: number) => post<Chamado>(`/api/v1/support/${id}/close/`),
  // RF081: aceitar vira conta a pagar no financeiro da loja
  decidirOrcamento: (id: number, accept: boolean) => post<Chamado>(`/api/v1/support/${id}/quote/`, { accept }),
};

// ------------------------------------------------------------------ modelos de e-mail (RF087)
export interface ModeloEmail {
  event: string;
  label: string;
  personalizado: boolean;
  subject: string;
  body: string;
}

export const emailsApi = {
  listar: () => request<(ModeloEmail | { marcadores: string[] })[]>('/api/v1/emails/templates/'),
  salvar: (evento: string, subject: string, body: string) =>
    request<ModeloEmail>(`/api/v1/emails/templates/${evento}/`, { method: 'PUT', body: JSON.stringify({ subject, body }) }),
  restaurar: (evento: string) => del<ModeloEmail>(`/api/v1/emails/templates/${evento}/`),
  previa: (evento: string, subject: string, body: string) =>
    post<{ subject: string; body: string }>(`/api/v1/emails/templates/${evento}/preview/`, { subject, body }),
};

export const nfeApi = {
  emit: (orderId: number) => post<Invoice>(`/api/v1/nfe/orders/${orderId}/emit/`),
  refresh: (invoiceId: number) => post<Invoice>(`/api/v1/nfe/invoices/${invoiceId}/refresh/`),
  cancel: (invoiceId: number, justification: string) =>
    post<Invoice>(`/api/v1/nfe/invoices/${invoiceId}/cancel/`, { justification }),
};

export const shippingApi = {
  label: (orderId: number) => post<Shipping>(`/api/v1/shipping/orders/${orderId}/label/`),
  tracking: (orderId: number) => post<Shipping>(`/api/v1/shipping/orders/${orderId}/tracking/`),
};

export const settingsApi = {
  get: () => request<StoreSettings>('/api/v1/settings/'),
  save: (dados: Record<string, Record<string, unknown>>) => patch<StoreSettings>('/api/v1/settings/', dados),
};

// Preenche o endereço a partir do CEP usando o ViaCEP (serviço público e gratuito).
// Se falhar, o cliente simplesmente digita o endereço.
export async function buscarCep(cep: string): Promise<Partial<Address> | null> {
  const digitos = cep.replace(/\D/g, '');
  if (digitos.length !== 8) return null;
  try {
    const resposta = await fetch(`https://viacep.com.br/ws/${digitos}/json/`);
    if (!resposta.ok) return null;
    const dados = await resposta.json();
    if (dados.erro) return null;
    // Só devolve o que veio preenchido, para não apagar o que o cliente já digitou
    const encontrado: Partial<Address> = {};
    if (dados.logradouro) encontrado.street = dados.logradouro;
    if (dados.bairro) encontrado.district = dados.bairro;
    if (dados.localidade) encontrado.city = dados.localidade;
    if (dados.uf) encontrado.state = dados.uf;
    return encontrado;
  } catch {
    return null;
  }
}

export const ordersApi = {
  list: (status?: string) => request<Paginated<Order>>(`/api/v1/orders/${query({ status })}`),
  cancel: (id: number) => post<Order>(`/api/v1/orders/${id}/cancel/`),
  markPaid: (id: number) => post<Order>(`/api/v1/orders/${id}/mark-paid/`),
  // Trocas e devoluções (RF052)
  pedirDevolucao: (id: number, kind: string, reason: string) =>
    post<Devolucao>(`/api/v1/orders/${id}/return-request/`, { kind, reason }),
  devolucoes: (status = 'pending') => request<Paginated<Devolucao>>(`/api/v1/orders/returns/?status=${status}`),
  decidirDevolucao: (id: number, accept: boolean, response: string, return_to_stock = true) =>
    post<Devolucao>(`/api/v1/orders/returns/${id}/decide/`, { accept, response, return_to_stock }),
  concluirDevolucao: (id: number) => post<Devolucao>(`/api/v1/orders/returns/${id}/complete/`),
  // Venda no balcão (PDV): o servidor recalcula preços e total
  venderNoBalcao: (dados: {
    items: { variant: number; quantity: number }[];
    payment_method: string;
    discount?: string;
    customer?: { cpf: string; name?: string; surname?: string; email?: string } | null;
  }) => post<Order>('/api/v1/orders/pos/', dados),
  exportCsv: (inicio?: string, fim?: string) =>
    baixarArquivo(`/api/v1/orders/export/${query({ start: inicio, end: fim })}`, `pedidos${inicio ? `-${inicio}` : ''}.csv`),
  summary: (dias = 30) => request<SalesSummary>(`/api/v1/orders/summary/?days=${dias}`),
  // Equipe da loja: avança o pedido pago (em produção -> pronto -> enviado -> entregue)
  changeStatus: (id: number, status: string) => post<Order>(`/api/v1/orders/${id}/status/`, { status }),
};

// Próximas etapas permitidas para cada status (igual a TRANSICOES_DA_EQUIPE no backend)
export const PROXIMOS_STATUS: Record<string, { status: string; rotulo: string }[]> = {
  payment_confirmed: [
    { status: 'in_production', rotulo: 'Em produção' },
    { status: 'ready_to_ship', rotulo: 'Pronto para envio' },
    { status: 'shipped', rotulo: 'Enviado' },
  ],
  in_production: [
    { status: 'ready_to_ship', rotulo: 'Pronto para envio' },
    { status: 'shipped', rotulo: 'Enviado' },
  ],
  ready_to_ship: [
    { status: 'shipped', rotulo: 'Enviado' },
    { status: 'delivered', rotulo: 'Entregue (retirada)' },
  ],
  shipped: [{ status: 'delivered', rotulo: 'Entregue' }],
};

// ------------------------------------------------------------------ formatação

export const formatarPreco = (valor: string | number) =>
  Number(valor).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });

export const STATUS_NFE: Record<string, string> = {
  processando_autorizacao: 'Processando',
  autorizado: 'Autorizada',
  erro_autorizacao: 'Rejeitada',
  erro_envio: 'Falha no envio',
  cancelado: 'Cancelada',
  denegado: 'Denegada',
};

export const STATUS_PEDIDO: Record<string, string> = {
  awaiting_payment: 'Aguardando pagamento',
  payment_confirmed: 'Pago',
  in_production: 'Em produção',
  ready_to_ship: 'Pronto para envio',
  shipped: 'Enviado',
  delivered: 'Entregue',
  canceled: 'Cancelado',
};
