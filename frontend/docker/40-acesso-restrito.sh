#!/bin/sh
# Define quem pode acessar o site, ANTES de o nginx iniciar.
# (O nginx oficial executa automaticamente os scripts de /docker-entrypoint.d/.)
#
#   SITE_PUBLICO=true          -> site aberto para todos (use só no lançamento)
#   SITE_USUARIO + SITE_SENHA  -> o navegador pede usuário e senha para ver QUALQUER página
#   nada definido              -> TUDO bloqueado ("falha fechado": esquecer a senha nunca abre o site)
set -e
CONF=/etc/nginx/acesso-restrito.conf

if [ "$SITE_PUBLICO" = "true" ]; then
    echo "# site público" > "$CONF"
    echo "[acesso] Site PÚBLICO: qualquer pessoa pode acessar."
elif [ -n "$SITE_USUARIO" ] && [ -n "$SITE_SENHA" ]; then
    # Senha guardada como hash SHA-512 (nunca em texto puro); mkpasswd já vem no Alpine
    HASH=$(printf '%s' "$SITE_SENHA" | mkpasswd -m sha512 -P 0)
    printf '%s:%s\n' "$SITE_USUARIO" "$HASH" > /etc/nginx/.htpasswd
    chown root:nginx /etc/nginx/.htpasswd && chmod 640 /etc/nginx/.htpasswd
    cat > "$CONF" <<CONF
auth_basic "Acesso restrito";
auth_basic_user_file /etc/nginx/.htpasswd;
add_header X-Robots-Tag "noindex, nofollow, noarchive" always;
CONF
    echo "[acesso] Site PRIVADO: pede usuário e senha."
else
    cat > "$CONF" <<CONF
deny all;
add_header X-Robots-Tag "noindex, nofollow, noarchive" always;
CONF
    echo "[acesso] ATENÇÃO: SITE_USUARIO/SITE_SENHA não definidos. Site TOTALMENTE BLOQUEADO."
fi
