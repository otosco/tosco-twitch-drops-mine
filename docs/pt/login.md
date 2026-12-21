← [README](../../README.md)

# Login na Twitch e recuperação

## Como entrar
Clique em **Entrar na Twitch**. Abre uma janela do Chrome, Edge ou Brave com perfil limpo. Faça login (senha e 2FA) **na página da Twitch**; a janela fecha sozinha. O app guarda só o token, nunca a senha.

## Sem navegador compatível
Use o modo manual: faça login, copie a URL final (`...#access_token=...`) e cole no painel.

## Trocar de conta
Botão **⇄ Contas** no topo: troque, adicione outra conta, entre com outra conta da Twitch ou desconecte.

## O login expirou
O painel mostra "Entrar na Twitch" de novo. Entre outra vez; seu histórico e ajustes continuam.

## Por que não login por código?
O token do fluxo por código (TV) autentica mas a Twitch devolve `dropCampaigns: null`. Só o fluxo do app Android lista campanhas.
