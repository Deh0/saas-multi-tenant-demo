// No Create React App, só variáveis que começam com REACT_APP_ chegam ao navegador.
// Defina no arquivo frontend/.env, por exemplo: REACT_APP_API_URL=http://lojax.localhost:8000
const API_URL = process.env.REACT_APP_API_URL;

export async function getProducts() {
  const response = await fetch(`${API_URL}/api/v1/catalog/products/`);
  return response.json();
}
