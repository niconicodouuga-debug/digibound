# Manual de Instruções do Digibound

O Digibound é um aplicativo Android escrito em Python (Kivy + Pyjnius) que converte aplicativos instalados em arquivos APK, duplica aplicativos como instâncias independentes e sincroniza dados de forma compatível com as regras do Android.

## Aviso Importante Sobre Este Pacote

O código-fonte está completo, mas **o APK não foi compilado aqui**: o ambiente em que o projeto foi gerado não tem internet nem Android SDK, e o Buildozer precisa dos dois. Os testes automáticos rodaram no computador apenas para a lógica que não depende do Android (reescrita do manifesto binário, reempacotamento do APK, divisão em splits, cópia com progresso). A interface Kivy e as chamadas à API do Android **não foram executadas em um aparelho**, então espere ajustes no primeiro build. Os caminhos abaixo geram o APK sem você precisar configurar nada manualmente.

## Conteúdo Do Pacote

- `main.py`: ponto de entrada.
- `ui`: telas, widgets e estilo (preto, azul muito escuro e verde neon).
- `appscanner`: varredura de aplicativos instalados com o PackageManager.
- `apkextractor`: cópia verificada (SHA-256) dos APKs instalados.
- `splitmanager`: detecção de split APK e criação de pacotes `.apks`.
- `apkconverter`: fluxo Selecionar → Converter para APK → Exportar.
- `appcloner`: duplicação por reempacotamento (manifesto, assinatura e instalação).
- `datasync`: análise de compatibilidade e sincronização.
- `backupmanager`: biblioteca de backups.
- `apkmanager`: importar, inspecionar, verificar e instalar pacotes.
- `androidbridge`: ponte com o SDK do Android (instalador, seletor de arquivos, intents, root).
- `settings` e `utils`: configurações, histórico e utilitários.
- `tests`: testes de desktop.
- `buildozer.spec`, `build.sh`, `.github/workflows/build.yml`: arquivos de build.

## Como Gerar O APK

### Opção 1: GitHub Actions (Sem Instalar Nada)

1. Crie um repositório no GitHub e envie todo o conteúdo da pasta `Digibound`.
2. Abra a aba Actions e execute o fluxo Build Digibound Apk (ele também roda a cada envio).
3. Ao terminar, baixe o artefato Digibound Apk. O primeiro build leva de 20 a 40 minutos.

### Opção 2: Ubuntu 22.04 Ou WSL No Windows

1. Copie a pasta para o Ubuntu ou WSL.
2. Execute `./build.sh`. São necessários internet e cerca de 10 GB livres.
3. O APK aparece na pasta `bin`.

### Opção 3: Google Colab

Em um notebook novo, envie o ZIP, extraia e rode `!bash build.sh` (remova o `sudo` se o Colab reclamar). Baixe o APK da pasta `bin`.

## Como Instalar No Celular

1. Envie o APK para o aparelho (cabo, nuvem, mensagem ou e-mail).
2. Abra o arquivo e permita a instalação de fontes desconhecidas quando o Android pedir.
3. Abra o Digibound e vá em Settings para conceder as permissões abaixo.

## Permissões Que O Digibound Pede

- **Visibilidade de todos os pacotes**: necessária para listar os aplicativos instalados.
- **Instalar pacotes desconhecidos**: necessária para instalar clones, atualizações e restaurações.
- **Remover pacotes**: usada somente para excluir clones, sempre com confirmação.
- **Acesso a todos os arquivos** (opcional): só para exportar em Downloads ou Documents. Sem ele, o Digibound exporta para a própria pasta do aplicativo.
- **Root** (opcional): somente para backup e cópia de dados privados entre aplicativos.

O Digibound **não usa** administrador de dispositivo e não contorna a segurança do Android. Funções que exigem root dizem isso com clareza e ficam desativadas sem ele.

## Como Usar

### Converter Um Aplicativo Em APK

1. Abra Select Application e escolha o aplicativo.
2. Toque em Convert To APK. Se o aplicativo usar split APK, escolha entre Original Split Package e Universal APK.
3. Ao final, use Share, Open Folder ou Export Again.

Aplicativos de APK único geram um `.apk`. Aplicativos com splits geram um `.apks` com todos os arquivos. O Universal APK só é produzido quando é seguro; para splits, o Digibound recusa e explica o motivo, em vez de entregar um arquivo quebrado. O aplicativo original nunca é alterado.

### Duplicar Um Aplicativo

1. Abra o aplicativo e toque em Duplicate Application.
2. Escolha o nome do clone e confirme a instalação no diálogo do Android.
3. Gerencie tudo em My Clones: abrir, renomear, trocar ícone, exportar, backup, restauração, sincronização e exclusão.

O clone recebe um nome de pacote novo (por exemplo, `com.exemplo.app.dgb1`), é assinado com uma chave do Digibound guardada no AndroidKeyStore e vira um aplicativo realmente separado, com dados e logins próprios. Limitações: aplicativos que verificam assinatura ou integridade, como alguns jogos e bancos, podem recusar rodar como clone, e o login do Google normalmente não funciona em clones. Aplicativos com `sharedUserId` não podem ser clonados.

### Sincronizar Dados Atuais

1. Em APK Manager, importe um APK mais novo do aplicativo.
2. Em Data Synchronization, escolha o pacote importado.
3. O Digibound confere pacote, certificado e versão. Se forem compatíveis, toque em Synchronize Current Data.

Um backup é criado antes. A atualização usa o instalador normal do Android, que preserva os dados quando o pacote e o certificado são iguais. Certificado diferente ou versão mais antiga são bloqueados, e nada é apagado automaticamente. Copiar dados entre um aplicativo e seu clone só é possível com root.

### Backups E Histórico

Backup Manager lista, restaura, renomeia, exporta e exclui backups. Backups de APK funcionam sempre. Backups de dados privados exigem root, e o Digibound nunca afirma ter feito um backup que o Android não permitiu. Operation History registra cada operação e pode ser limpo.

## Como Enviar E Compartilhar

- **O APK**: depois de gerar, envie o arquivo por WhatsApp, Telegram, e-mail ou nuvem. Dentro do Digibound, os pacotes exportados têm o botão Share.
- **O projeto**: compartilhe o ZIP completo ou publique a pasta em um repositório do GitHub (o fluxo de build já vem pronto).
- **Pacotes exportados**: o botão Share usa o FileProvider do aplicativo. Se o compartilhamento falhar, o Digibound mostra o caminho do arquivo.

## Como Duplicar O Projeto Para Ter Duas Cópias Do Digibound

Para instalar duas versões lado a lado, edite `buildozer.spec` na cópia: troque `package.name` (por exemplo, para `digibound2`) e `title`. Pacotes diferentes convivem no mesmo aparelho.

## Como Converter O Código Em APK

Use qualquer uma das três opções de build acima. Em resumo: Buildozer lê o `buildozer.spec`, baixa o Android SDK e NDK, compila o Python e o Kivy para Android e empacota tudo em `bin/digibound-1.0.0-arm64-v8a_armeabi-v7a-debug.apk`. Para uma versão de lançamento, use `buildozer android release` e assine o resultado com sua própria chave.

## Solução De Problemas

- **O build falha em `res_xml` ou `@xml/file_paths`**: sua versão do Buildozer não reconhece essa opção. Apague as linhas `android.extra_manifest_application_arguments`, `android.add_resources` e `android.res_xml` do `buildozer.spec`. O app compila, mas o botão Share não funciona.
- **A lista de aplicativos vem vazia ou incompleta**: confirme que o build inclui a permissão `QUERY_ALL_PACKAGES`.
- **Clone não instala**: veja a mensagem de erro do instalador; conflito de provedores ou aplicativos que exigem a assinatura original são as causas mais comuns.
- **Exportar para Downloads falha**: conceda All Files Access em Settings.

## Limitações Honestas

- Universal APK a partir de splits não é feito no aparelho.
- Dados privados de outros aplicativos só são acessíveis com root.
- Clones não enganam verificações de assinatura nem de integridade do Google Play.
- O Android pode restringir o instalador em versões novas; o Digibound mostra a mensagem real do sistema.

## Testes

No computador, com Python 3: `python3 tests/test_core.py`. Os testes cobrem a reescrita do manifesto binário (UTF-8 e UTF-16), o alinhamento do APK reempacotado, a classificação de splits e a cópia com progresso e cancelamento.
