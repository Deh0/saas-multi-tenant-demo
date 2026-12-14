// Tipos que espelham as respostas da API do Django.

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface User {
  id: number;
  email: string;
  name: string;
  surname: string;
  cpf: string;
  phone_number: string | null;
  date_of_birth?: string | null;
  is_staff: boolean;
  is_tenant_staff: boolean; // faz parte da equipe desta loja? (mostra o painel)
  email_verified: boolean;
  two_factor_enabled?: boolean;
  erp_modules?: string[]; // módulos do ERP liberados (dono: todos)
  is_owner?: boolean;
  role_name?: string | null; // cargo (RF038)
  must_change_password?: boolean; // senha provisória: precisa criar a própria
}

export interface CouponPreview {
  code: string;
  description: string;
  discount_type: 'percentage' | 'fixed' | 'free_shipping';
  discount: string; // desconto nos produtos, calculado pelo servidor
  free_shipping: boolean;
}

export interface Coupon {
  id: number;
  code: string;
  description: string;
  discount_type: 'percentage' | 'fixed' | 'free_shipping';
  discount_value: string;
  max_discount_value: string | null;
  minimum_purchase_value: string | null;
  usage_limit: number | null;
  usage_limit_per_user: number | null;
  usage_count: number;
  start_date: string | null;
  end_date: string | null;
  is_active: boolean;
}

export interface Notificacao {
  id: number;
  kind: string;
  title: string;
  message: string;
  link: string;
  lida: boolean;
  created_at: string;
}

export interface SalesSummary {
  dias: number;
  meta_do_mes: { meta: string; vendido: string; percentual: number } | null;
  producao_atrasada?: { id: number; peca: string; pendente: number; dias: number }[];
  serie?: { granularidade: 'dia' | 'mes'; pontos: { data: string; receita: string; pedidos: number }[] };
  parados: { dias: number; produtos: { produto: string; disponivel: number }[] };
  receita: string;
  receita_anterior: string;
  pedidos: number;
  pedidos_anterior: number;
  ticket_medio: string;
  a_enviar: number;
  aguardando_pagamento: number;
  mais_vendidos: { produto: string; quantidade: number; receita: string }[];
  estoque_baixo: { produto: string; disponivel: number; minimo: number }[];
}

export interface CategoriaFinanceira {
  id: number;
  name: string;
  kind: 'income' | 'expense';
  is_active: boolean;
  system_key: string;
}

export interface Lancamento {
  id: number;
  kind: 'income' | 'expense';
  category: number;
  category_name: string;
  description: string;
  amount: string;
  due_date: string;
  paid_at: string | null;
  status: 'paid' | 'open' | 'overdue';
  source: string;
  order: number | null;
  notes: string;
  created_by_name: string;
}

export interface FluxoDeCaixa {
  inicio: string;
  fim: string;
  saldo_inicial: string;
  entradas: string;
  saidas: string;
  saldo_final: string;
  lucro_liquido: string;
  por_categoria: { categoria: string; tipo: 'income' | 'expense'; total: string }[];
  a_pagar_em_aberto: string;
  a_receber_em_aberto: string;
}

export interface Fornecedor {
  id: number;
  name: string;
  document: string;
  whatsapp: string;
  email: string;
  address: string;
  declared_lead_time_days: number | null;
  notes: string;
  is_active: boolean;
  products: { id: number; product: number; product_name: string; unit_cost: string | null; is_primary: boolean }[];
}

export interface FornecedorDetalhe extends Fornecedor {
  prazo_medio_solicitacao_dias: number | null;
  prazo_medio_entrega_dias: number | null;
  compras_finalizadas: number;
  historico: Compra[];
}

export type StatusCompra = 'pending' | 'confirmed' | 'shipped' | 'delivered' | 'finished' | 'canceled';

export interface Compra {
  id: number;
  supplier: number;
  supplier_name: string;
  status: StatusCompra;
  status_display: string;
  notes: string;
  items: {
    id: number;
    product_variant: number;
    product_name: string;
    variant_name: string;
    quantity: number;
    unit_cost: string | null;
    received_quantity: number | null;
  }[];
  requested_by_name: string;
  requested_at: string;
  whatsapp_url: string | null;
}

export interface SugestaoCompra {
  variant: number;
  produto: string;
  disponivel: number;
  minimo: number;
  fornecedores: { id: number; nome: string; custo: string | null; principal: boolean }[];
}

export interface ClienteResumo {
  id: number;
  nome: string;
  email: string; // mascarado
  cpf: string; // mascarado
  pedidos: number;
  total_gasto: string;
  ultimo_pedido: string | null;
  recorrente: boolean;
}

export interface PerfilCliente {
  id: number;
  nome: string;
  recorrente: boolean;
  cliente_desde: string;
  email_confirmado: boolean;
  aceita_ofertas: boolean;
  pedido_em_andamento: boolean;
  contato: { email: string; telefone: string; cpf: string; enderecos: string[] };
  resumo: {
    pedidos: number;
    total_gasto: string;
    cancelados: number;
    itens_no_carrinho: number;
    pagamentos_recusados: number;
    cupons_usados: number;
  };
  pedidos: { id: number; data: string; status: string; total: string }[];
  avaliacoes: { produto: string; nota: number; status: string; data: string }[];
}

export interface IndicadoresClientes {
  total: number;
  novos: number;
  recorrentes: number;
  regra_recorrente: { pedidos_minimos: number; dias: number };
  dias: number;
}

export interface Cargo {
  id: number;
  name: string;
  description: string | null;
  permissions: string[];
  status: string;
  funcionarios: number;
}

export interface Funcionario {
  id: number;
  nome: string;
  email: string;
  role: number | null;
  cargo: string | null;
  employee_function: string | null;
  admission_date: string | null;
  termination_date: string | null;
  status: string;
  permissions_override: string[] | null;
  modulos: string[];
  dois_fatores: boolean;
  ultimo_acesso: string | null;
  senha_provisoria?: string;
  desempenho?: { dias: number; vendas: number; total: string };
  atividades?: { data: string; acao: string; detalhes: Record<string, unknown> }[];
}

export interface Devolucao {
  id: number;
  order: number;
  order_total: string;
  customer: string;
  kind: 'regret' | 'defect' | 'exchange';
  kind_display: string;
  reason: string;
  status: 'pending' | 'accepted' | 'denied' | 'done';
  status_display: string;
  response: string;
  created_at: string;
}

export interface OrdemProducao {
  id: number;
  product_variant: number;
  product_name: string;
  quantity: number;
  start_date: string;
  due_date: string;
  status: 'waiting' | 'in_progress' | 'done' | 'canceled';
  status_display: string;
  atrasada: boolean;
  dias_de_atraso: number;
  responsible: number | null;
  responsible_name: string | null;
  produced_quantity: number | null;
  finished_by_name: string | null;
  notes: string;
  etapas: { id: number; name: string; sequence: number; responsible_name: string | null; due_date: string | null; done_at: string | null; done_by_name: string | null }[];
  materiais: { produto: string; por_unidade: number }[];
}

export interface Campanha {
  id: number;
  name: string;
  description: string;
  discount_type: 'percentage' | 'fixed';
  discount_value: string;
  start_at: string;
  end_at: string;
  is_active: boolean;
  products: number[];
  collections: number[];
  vigente: boolean;
  desempenho?: { pedidos: number; receita: string; unidades: number; mais_vendidos: { produto: string; quantidade: number }[] };
}

export interface PagamentoGestao {
  id: number;
  pedido: number;
  cliente: string;
  forma: string;
  valor: string;
  status: string;
  detalhe: string | null;
  parcelas: number | null;
  canal: string;
  data: string;
  suspeita: string | null;
}

export interface NotaFiscalGestao {
  id: number;
  pedido: number;
  pedido_status: string;
  cliente: string;
  numero: string;
  serie: string | null;
  valor: string;
  status: string;
  motivo_rejeicao: string | null;
  danfe_url: string | null;
  xml_url: string | null;
  data: string;
}

export interface Chamado {
  id: number;
  protocol: string;
  subject: string;
  category: string;
  category_display: string;
  status: string;
  status_display: string;
  opened_by_name: string;
  created_at: string;
  updated_at: string;
  quote_amount: string | null;
  quote_days: number | null;
  quote_status: '' | 'requested' | 'quoted' | 'accepted' | 'declined';
  mensagens?: { author_kind: 'store' | 'platform'; author_name: string; text: string; created_at: string }[];
}

export interface StoreInfo {
  name: string; // nome fantasia (ou razão social, se não houver)
  corporate_name: string;
  trade_name: string | null;
  cnpj: string | null;
  email: string;
  phone_number: string | null;
  logo_url: string | null;
  description: string | null;
}

export interface Category {
  id: number;
  name: string;
  description: string | null;
  status: string;
}

export interface ProductImage {
  id: number;
  image_url: string;
  alt_text: string | null;
  is_primary: boolean;
}

export interface Product {
  id: number;
  name: string;
  sku: string;
  slug: string;
  short_description: string | null;
  price: string; // o Django envia decimais como texto, para não perder precisão
  status: string;
  ncm: string | null;
  weight: string | null;
  height: string | null;
  width: string | null;
  length: string | null;
  category: number | null;
  category_name: string | null;
  primary_image: string | null;
  available_stock: number;
  // Variações (cor/tamanho). Todo produto tem ao menos a variação padrão, onde fica o estoque.
  variants: ProductVariant[];
  rating_average?: number | null; // média das avaliações publicadas
  rating_count?: number;
}

export interface PublicReview {
  id: number;
  rating: number;
  title: string;
  comment: string;
  store_reply: string;
  author: string; // "Maria S."
  created_at: string;
}

export interface StaffReview extends PublicReview {
  status: 'pending' | 'approved' | 'rejected';
  product: number;
  product_name: string;
  order: number | null;
}

export interface ProductVariant {
  id: number;
  sku: string;
  color: string | null;
  size: string | null;
  final_price: string;
  base_price?: string; // preço sem campanha (para mostrar "de/por")
  campaign_name?: string | null;
  available_stock: number;
}

export interface CartItem {
  id: number;
  variant: number;
  product: number;
  color: string | null;
  size: string | null;
  product_name: string;
  product_slug: string;
  quantity: number;
  unit_price: string;
  subtotal: string;
}

export interface Cart {
  id: number;
  items: CartItem[];
  total: string;
}

export type OrderStatus =
  | 'awaiting_payment'
  | 'payment_confirmed'
  | 'in_production'
  | 'ready_to_ship'
  | 'shipped'
  | 'delivered'
  | 'canceled';

export interface Address {
  cep: string;
  street: string;
  number: string;
  complement?: string;
  district: string;
  city: string;
  state: string;
}

export interface ShippingOption {
  id: number;
  name: string;
  company: string;
  price: string;
  delivery_days: number | null;
}

export interface Shipping {
  shipping_method: string;
  carrier: string | null;
  price: string;
  delivery_days: number | null;
  tracking_number: string | null;
  delivery_status: string;
  label_url: string | null;
}

export interface Invoice {
  id: number;
  status: string;
  invoice_number: string;
  series: string | null;
  access_key: string | null;
  danfe_url: string | null;
  xml_url: string | null;
  rejection_reason: string | null;
}

export interface Payment {
  id: number;
  payment_method: string;
  status: string;
  status_detail: string | null;
  amount: string;
  installments: number | null;
  pix_qr_code: string | null;
  pix_qr_code_base64: string | null;
  pix_expires_at: string | null;
}

export interface CheckoutConfig {
  enabled: boolean;
  public_key: string | null;
  shipping_enabled: boolean;
}

export interface Order {
  id: number;
  status: OrderStatus;
  customer_email: string;
  subtotal_price: string;
  freight_value: string;
  discount_value: string;
  coupon_code?: string | null;
  channel?: 'online' | 'balcao';
  sold_by_name?: string | null;
  returns?: { id: number; kind: string; status: string; status_display: string; response: string }[];
  total_price: string;
  items: {
    id: number;
    product: number;
    product_variant: number;
    product_name_snapshot: string;
    variant_snapshot: string | null;
    quantity: number;
    unit_price: string;
    subtotal: string;
  }[];
  history: { status: OrderStatus; changed_at: string }[];
  delivery_address: Address | null;
  shipping: Shipping | null;
  payments: Payment[];
  invoice: Invoice | null;
  created_at: string;
}

export interface Stock {
  id: number;
  variant: number;
  product: number;
  product_name: string;
  product_sku: string;
  quantity: number;
  reserved_quantity: number;
  available: number;
  color: string | null;
  size: string | null;
  minimum_quantity: number;
  low_stock: boolean;
}

// Configurações da loja. Campos secretos só são enviados; a API devolve apenas "<campo>_set".
export interface StoreSettings {
  payment: { mp_public_key: string; mp_access_token_set: boolean; mp_webhook_secret_set: boolean };
  shipping: {
    me_token_set: boolean;
    me_sandbox: boolean;
    contact_email: string;
    sender_name: string;
    sender_phone: string;
    sender_document: string;
    sender_state_registration: string;
    postal_code: string;
    street: string;
    number: string;
    complement: string;
    district: string;
    city: string;
    state: string;
  };
  fiscal: {
    focus_token_set: boolean;
    focus_sandbox: boolean;
    auto_issue: boolean;
    cnpj: string;
    state_registration: string;
    tax_regime: string;
    legal_name: string;
    trade_name: string;
    state: string;
    nature_of_operation: string;
    cfop_internal: string;
    cfop_interstate: string;
    icms_csosn: string;
    pis_cofins_cst: string;
  };
}
