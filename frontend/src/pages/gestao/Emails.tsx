import { useCallback, useEffect, useState } from "react";

import Mensagem from "../../components/Mensagem";
import { emailsApi, ModeloEmail } from "../../services/api";

// Modelos de e-mail dos pedidos (RF087): a loja escreve com a própria voz.
// Os marcadores entre chaves são trocados pelos dados do pedido na hora do envio.
export default function Emails() {
  const [modelos, setModelos] = useState<ModeloEmail[]>([]);
  const [marcadores, setMarcadores] = useState<string[]>([]);
  const [editando, setEditando] = useState<ModeloEmail | null>(null);
  const [previa, setPrevia] = useState<{
    subject: string;
    body: string;
  } | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const carregar = useCallback(() => {
    emailsApi
      .listar()
      .then((lista) => {
        setModelos(lista.filter((m): m is ModeloEmail => "event" in m));
        const extra = lista.find((m) => "marcadores" in m) as
          | { marcadores: string[] }
          | undefined;
        setMarcadores(extra?.marcadores ?? []);
      })
      .catch((e) => setErro((e as Error).message));
  }, []);
  useEffect(carregar, [carregar]);

  const executar = async (acao: () => Promise<unknown>, sucesso: string) => {
    setErro(null);
    setAviso(null);
    try {
      await acao();
      setAviso(sucesso);
      setEditando(null);
      setPrevia(null);
      carregar();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <div className="gestao">
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={aviso} />
      <p>
        Personalize os e-mails que o cliente recebe em cada etapa do pedido.
        Marcadores disponíveis:{" "}
        {marcadores.map((m) => (
          <code key={m} className="marcador">
            {m}
          </code>
        ))}
      </p>
      <ul className="lista-simples">
        {modelos.map((m) => (
          <li key={m.event}>
            <strong>{m.label}</strong>{" "}
            {m.personalizado ? (
              <span className="selo">Personalizado</span>
            ) : (
              <span className="detalhe">(texto padrão)</span>
            )}{" "}
            <button
              type="button"
              className="link"
              onClick={() => {
                setEditando(m);
                setPrevia(null);
              }}
            >
              Editar
            </button>
            {m.personalizado && (
              <button
                type="button"
                className="link"
                onClick={() =>
                  executar(
                    () => emailsApi.restaurar(m.event),
                    "Voltou ao texto padrão.",
                  )
                }
              >
                Restaurar padrão
              </button>
            )}
          </li>
        ))}
      </ul>

      {editando && (
        <section className="caixa-gestao">
          <h2>{editando.label}</h2>
          <form
            className="form-avaliacao"
            onSubmit={(e) => {
              e.preventDefault();
              executar(
                () =>
                  emailsApi.salvar(
                    editando.event,
                    editando.subject,
                    editando.body,
                  ),
                "Modelo salvo.",
              );
            }}
          >
            <label>
              Assunto
              <input
                required
                maxLength={200}
                value={editando.subject}
                onChange={(e) =>
                  setEditando({ ...editando, subject: e.target.value })
                }
              />
            </label>
            <label>
              Texto
              <textarea
                required
                rows={10}
                maxLength={5000}
                value={editando.body}
                onChange={(e) =>
                  setEditando({ ...editando, body: e.target.value })
                }
              />
            </label>
            <div className="acoes">
              <button type="submit">Salvar</button>
              <button
                type="button"
                className="secundario"
                onClick={() =>
                  emailsApi
                    .previa(editando.event, editando.subject, editando.body)
                    .then(setPrevia)
                    .catch((e) => setErro((e as Error).message))
                }
              >
                Pré-visualizar
              </button>
              <button
                type="button"
                className="link"
                onClick={() => setEditando(null)}
              >
                Cancelar
              </button>
            </div>
          </form>
          {previa && (
            <div className="previa-email">
              <strong>{previa.subject}</strong>
              <pre>{previa.body}</pre>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
