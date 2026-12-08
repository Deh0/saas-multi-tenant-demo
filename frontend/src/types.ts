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
  is_staff: boolean;
  is_tenant_staff: boolean; // faz parte da equipe desta loja? (mostra o painel)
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
  category: number | null;
  category_name: string | null;
  images: ProductImage[];
  available_stock: number;
}

export interface CartItem {
  id: number;
  product: number;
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

export type OrderStatus = 'awaiting_payment' | 'paid' | 'cancelled';

export interface Order {
  id: number;
  status: OrderStatus;
  customer_email: string;
  subtotal_price: string;
  freight_value: string;
  discount_value: string;
  total_price: string;
  items: { id: number; product: number; product_name_snapshot: string; quantity: number; unit_price: string; subtotal: string }[];
  history: { status: OrderStatus; changed_at: string }[];
  created_at: string;
}

export interface Stock {
  id: number;
  product: number;
  product_name: string;
  product_sku: string;
  quantity: number;
  reserved_quantity: number;
  available: number;
  minium_quantity: number;
  low_stock: boolean;
}
