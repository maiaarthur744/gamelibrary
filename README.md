# Game Library

Uma página local que mostra **todos os seus jogos de várias lojas num lugar só**: Steam, GOG e Epic Games, mais uma lista manual para o que não tem API (Battle.net, Amazon Games, consoles etc.).

Não é um launcher: ele só lista o que você tem. O destaque é **agrupar o mesmo jogo comprado em lojas diferentes**, para você ver o que está repetido e onde.

Tudo roda na sua máquina. Seus dados ficam em uma pasta local e nada é enviado para servidor nenhum (além das chamadas às próprias lojas e, só quando você clica, ao HowLongToBeat).

## Funcionalidades

- Ver a biblioteca unificada, em **grade com capas** ou em **lista**
- Ver quais jogos estão em **mais de uma loja**
- Filtrar por loja
- Buscar por nome, desenvolvedora ou tag e ordenar por nome, plataformas, horas jogadas ou jogado recentemente
- Marcar **status** (um jogo pode ter vários ao mesmo tempo): Jogando, Jogado, Para jogar, Para jogar novamente, Abandonado, Multiplayer/Co-op, Sem fim e Não jogado
- Dar uma **nota de 0,5 a 5 estrelas**, escrever **anotações ou um review** e registrar a **data de início e de fim** de cada jogo
- Ver e editar a **desenvolvedora**, o **ano de lançamento** e as **horas jogadas** de cada jogo
- Buscar **quanto tempo leva para zerar** um jogo, no site HowLongToBeat, só quando você clica no botão
- **Adicionar jogos manualmente** pela interface, sem editar os arquivos na mão
- **Trocar a capa** de qualquer jogo por um link ou por uma imagem do seu computador
- Criar **tags** com os nomes que quiser e filtrar por elas
- **Ocultar** jogos que você não quer ver, ou **Remover** de vez os que você adicionou à mão
- **Separar** jogos que foram agrupados por engano
- **Adicionar e editar** status e plataformas, **renomear tags** e **esconder** as seções de filtros
- **Exportar e importar** a sua organização, inteira ou só uma parte, para passar para outro computador ou atualizar um deles

## Requisitos

- **Python 3.11 ou mais novo** (`python3 --version` para conferir)
- Contas nas lojas que você quer listar
- Para a Steam: uma chave de API gratuita

Foi desenvolvido e testado no **macOS**. O `GameLibrary.command` (Mac/Linux) foi testado numa instalação limpa. O `GameLibrary.bat` (Windows) foi conferido por testes automáticos de sintaxe, mas **ainda não foi executado num Windows de verdade**: se algo falhar, copie a mensagem de erro.

## Instalação sem terminal

Há um arquivo que instala tudo sozinho e abre um menu, então não precisa digitar comandos:

- **Windows:** `GameLibrary.bat`
- **Mac / Linux:** `GameLibrary.command`

**Passo a passo (Windows)**

1. Instale o **Python 3.11 ou mais novo** em <https://www.python.org/downloads/windows/>. Na primeira tela do instalador, **marque "Add python.exe to PATH"**.
2. Baixe o projeto, extraia o zip numa pasta que você vá manter e abra a pasta.
3. Dê dois cliques em `GameLibrary.bat`. Se o Windows perguntar se confia no arquivo, escolha executar. Na **primeira vez** ele cria o ambiente e instala as dependências (leva alguns minutos e precisa de internet). Nas próximas vezes abre direto o menu.
4. Para ter um atalho na área de trabalho: clique com o botão direito em `GameLibrary.bat` > **Enviar para** > **Área de trabalho (criar atalho)**.

**O menu**

| Opção | O que faz                                                                              |
| ----- | -------------------------------------------------------------------------------------- |
| 1     | Abre o app no navegador. Deixe a janela aberta enquanto usa; fechá-la encerra o app.   |
| 2     | Sincroniza todas as lojas (Steam, GOG, Epic e a lista manual).                         |
| 3     | Sincroniza só uma loja.                                                                |
| 4     | Configura a Steam: pergunta a chave de API e o SteamID64 e salva.                      |
| 5     | Faz o login na GOG.                                                                    |
| 6     | Faz o login na Epic.                                                                   |
| 7     | Atualiza o programa: reinstala as dependências (use depois de baixar uma versão nova). |

Na primeira vez, use as opções **4**, **5** e **6** (só as lojas que você usa) e depois a **2**. No dia a dia, a opção **1** é o suficiente; use a **2** quando comprar jogos novos.

> Se mover ou renomear a pasta depois de instalar, apague a pasta oculta `.venv` dentro dela e abra o arquivo de novo: ele recria o ambiente.

## Instalação manual

```bash
git clone <endereço do repositório>
cd gamelibrary

python3 -m venv .venv
source .venv/bin/activate        # no Windows: .venv\Scripts\activate
pip install -e .
```

Depois de ativar o ambiente, o comando `gamelibrary` fica disponível.

## Conectando suas contas

Você não precisa configurar todas as lojas. Conecte só as que usa e rode o `sync` para elas.

### Steam

1. Gere uma chave de API em <https://steamcommunity.com/dev/apikey> (qualquer nome de domínio serve, por exemplo `localhost`).
2. Descubra seu **SteamID64**, um número de 17 dígitos. Cole a URL do seu perfil em <https://steamid.io> e copie o "steamID64".
3. No Steam, deixe **Detalhes dos jogos** como **Público**. Sem isso a API devolve uma lista vazia.
4. Salve a chave e o ID rodando `gamelibrary steam-setup` (ou a opção 4 do menu do `GameLibrary.bat`). Ele pergunta os dois valores, confere o formato e grava no arquivo `.env`. Se preferir, copie o arquivo de exemplo e preencha à mão:

   ```bash
   cp .env.example .env
   ```

   ```
   STEAM_API_KEY=sua_chave_aqui
   STEAM_ID=seu_steam_ID_aqui
   ```

5. Rode:

   ```bash
   gamelibrary sync steam
   ```

### GOG

O login é feito uma vez pelo navegador. Não há chave para configurar.

1. Rode:

   ```bash
   gamelibrary gog-login
   ```

2. O programa mostra uma URL. Abra no navegador e faça login na sua conta GOG.
3. Depois do login você cai numa página em branco, é normal. Copie a **URL inteira** da barra de endereço (ela termina com `?code=...`).
4. Cole essa URL no terminal, onde ele pede `URL or code:`, e aperte Enter.
5. Rode:

   ```bash
   gamelibrary sync gog
   ```

O token fica salvo em `data/gog_token.json` e é renovado automaticamente. Só repita o login se o `sync` avisar que você não está autenticado.

### Epic Games

A Epic não tem API pública de biblioteca. Por isso o projeto usa o [Legendary](https://github.com/derrod/legendary), uma ferramenta open source que já vem instalada.

1. Rode:

   ```bash
   gamelibrary epic-login
   ```

2. Ele abre a página de login da Epic no navegador. Depois do login aparece um JSON com um campo `authorizationCode`. Copie só o valor (sem aspas) e cole no terminal quando ele pedir.
3. Rode:

   ```bash
   gamelibrary sync epic
   ```

A sessão da Epic é guardada pelo próprio Legendary, no perfil do seu usuário (fora da pasta do projeto).

> **A primeira sincronização da Epic demora alguns minutos, e termina numa execução só.** O Legendary busca os dados de cada jogo que ainda não tem em cache (cerca de 2 chamadas por jogo, mais 1 por jogo de terceiros, como os resgatados na Ubisoft ou na EA). O app espaça essas chamadas (0,3 s entre elas) e mostra cada uma no terminal; numa biblioteca de 214 jogos e 30 itens de terceiros simulada nos testes foram 464 chamadas, o que leva uns 3 a 5 minutos com o espaçamento. Deixe terminar. Depois disso o cache fica preenchido e os syncs seguintes fazem poucas chamadas.

### Battle.net, Amazon Games e outros (manual)

Essas lojas não oferecem uma forma de listar a biblioteca via API, então você adiciona os jogos à mão. Existem duas maneiras:

**Pela interface.** Abra o app e clique em **+ Adicionar jogo**. Escolha a plataforma, informe o título e, se quiser, o link da capa, as horas jogadas e o link da loja. O jogo é gravado em `data/manual.json` e aparece na hora, sem precisar rodar `sync`. Na lista de licenças do jogo, as adicionadas à mão aparecem marcadas com "adicionado à mão".

**Ocultar ou remover?** _Ocultar_ só esconde o jogo da lista (e dá para reexibir em "Mostrar ocultos"); serve para qualquer jogo. _Remover jogo_, o botão ao lado de "Ocultar da lista" na parte de baixo do jogo (ele só aparece para jogos adicionados à mão), **apaga o jogo do banco e do `manual.json`**. Se o mesmo card tiver uma cópia do sync e outra adicionada à mão, o botão vira "Remover cópia manual (Steam)" e apaga só a manual. Suas notas, nota, tags e status continuam guardados, e voltam se você adicionar o jogo de novo. Licenças que vieram do sync (Steam, GOG, Epic) não têm o botão, porque o próximo sync as traria de volta; para elas, use Ocultar.

**Editando o arquivo.** Se preferir, copie o modelo e edite:

```bash
cp data/manual.example.json data/manual.json
```

```json
[
  {
    "platform": "battlenet",
    "title": "Diablo IV",
    "cover_url": "https://exemplo.com/diablo4.jpg",
    "playtime_minutes": 1200,
    "url": "https://..."
  }
]
```

- `platform` e `title` são obrigatórios. `battlenet` e `amazon` já têm nome e cor próprios na interface. Qualquer outro nome funciona, com uma cor cinza.
- `steam`, `gog` e `epic` também funcionam. O banco guarda de onde veio cada jogo, então o `sync steam` não apaga o que você adicionou à mão e o `sync manual` não apaga os jogos da Steam. Se a loja passar a trazer um jogo que você tinha adicionado, ele aparece duas vezes no mesmo card; é só remover o que foi adicionado à mão.
- `cover_url` (link de uma imagem), `playtime_minutes`, `url` e `platform_id` são opcionais.

Depois de editar o arquivo à mão, rode `gamelibrary sync manual` e recarregue a página.

## Usando

```bash
gamelibrary sync            # atualiza todas as lojas de uma vez
gamelibrary sync steam      # ou só uma: steam, gog, epic, manual
gamelibrary serve           # abre a interface em http://127.0.0.1:8765
```

Para atualizar a biblioteca depois de comprar jogos novos, rode `gamelibrary sync` e recarregue a página.

Se uma loja falhar, as outras continuam e o erro aparece no terminal.

Outras opções:

- `gamelibrary serve --port 9000` usa outra porta, e `--no-browser` não abre o navegador sozinho.
- `gamelibrary list -s witcher` busca no terminal, e `-p gog` filtra por loja.

## Chamadas externas

O app foi feito para falar com as lojas o mínimo possível, e para você enxergar cada chamada.

**Quando acontecem.** Só durante o `gamelibrary sync`, nos comandos de login (`gog-login`, `epic-login`) e quando você clica em **Buscar tempo para zerar** em um jogo (veja [Tempo para zerar](#tempo-para-zerar-howlongtobeat)). Abrir a página (`serve`), buscar, filtrar, marcar status, escrever notas, adicionar jogos à mão e trocar capas são operações locais e **não fazem nenhuma chamada**. Isso é imposto no código (todo pedido passa por `gamelibrary/net.py`, que recusa chamadas fora desses momentos).

**O que aparece no terminal.** Cada chamada gera uma linha com a loja, o endereço, o resultado e quanto do limite foi usado:

```
[net] steam  GET api.steampowered.com/IPlayerService/GetOwnedGames/v1/ -> 200 (0.4s) [1/20]
[net] gog    GET embed.gog.com/account/getFilteredProducts -> 200 (0.6s) [1/20]
[net] epic   GET launcher-public-service-prod06.ol.epicgames.com/launcher/api/public/assets/Windows -> 200 (0.5s) [3/2000]
[net] Resumo: steam 1, gog 1, epic 3. Total: 5 chamadas externas.
```

**Quantas chamadas, em geral**

| Loja  | Por sync                                                                                                                                                                                                                                         |
| ----- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Steam | 1 (a lista de jogos). Só pergunta pela capa, pela desenvolvedora e pelo ano de jogos novos: 1 chamada extra a cada 50 jogos que a loja ainda não foi consultada. O primeiro sync gasta um pouco mais: cerca de 5 chamadas extras para 220 jogos. |
| GOG   | Algumas: uma por página da biblioteca, mais uma para renovar o login quando ele expira.                                                                                                                                                          |
| Epic  | Poucas (menos de 10) quando o cache do Legendary já está preenchido.                                                                                                                                                                             |

**Limites de segurança**

- Há um teto de segurança de chamadas por loja em cada sync: Steam 20, GOG 20, Epic 2000. Cada busca no HowLongToBeat tem o teto de 20 (uma busca normal gasta de 2 a 5). Ele existe para barrar um erro que ficasse em laço, não para limitar o uso normal. Ao chegar no teto, o app para **antes** de enviar a próxima e avisa.
- Os pedidos têm um intervalo mínimo de 0,3 s entre eles, sem rajadas.
- Para mudar o teto: `GAMELIBRARY_MAX_REQUESTS=10 gamelibrary sync`.
- **Epic na primeira vez:** o Legendary busca os metadados de cada jogo que ainda não tem em cache, centenas de chamadas. Sozinho ele as dispararia de uma vez, em 16 threads; aqui elas saem espaçadas (0,3 s entre cada uma) e a primeira sincronização termina numa execução só, em alguns minutos. Depois disso os syncs seguintes são curtos.
- `gamelibrary sync steam --refresh-covers` pergunta de novo pelas capas de todos os jogos (muitas chamadas; só use se as capas da Steam estiverem erradas).

## Como funciona

```
Steam (API oficial) ──┐
GOG (endpoints do site)├─► providers ─► data/library.db (SQLite) ─► agrupamento ─► interface web
Epic (via Legendary) ──┤                                                           (localhost)
manual.json ───────────┘
```

- Cada loja tem um **provider** em `gamelibrary/providers/` que devolve a lista de jogos no mesmo formato. O `sync` apaga e regrava os jogos daquela loja no banco, então jogos removidos da conta também somem.
- O **agrupamento** (`gamelibrary/grouping.py`) compara os títulos ignorando ™, ®, acentos, pontuação e o "The" do início, e descarta sufixos de edição como "Game of the Year Edition", "Definitive Edition" e "Director's Cut".
- O servidor (`gamelibrary/server.py`) só aceita conexões da própria máquina e serve a página em `gamelibrary/static/index.html`, sem nenhuma etapa de build.

### Desenvolvedora, ano e horas

No painel de cada jogo há três campos que você pode editar:

- **Desenvolvedora.** A Steam e a Epic informam sozinhas. Para a GOG e os jogos manuais o campo começa vazio e você digita. O que você digita vale sempre mais que o automático; para voltar ao automático, apague o texto. A busca da página também procura pela desenvolvedora.
- **Lançamento (ano).** Aparece ao lado da desenvolvedora, só no painel do jogo. A **GOG** informa o ano na própria lista da biblioteca, e a **Steam** na mesma chamada da desenvolvedora e das capas, então nenhuma das duas gasta chamada extra. Se o jogo está em mais de uma loja, vale o ano **mais antigo**, porque as reedições são sempre mais novas. A **Epic** não informa o lançamento (as datas que ela guarda são de quando o jogo entrou na loja, e erram por anos), então para jogos só da Epic, jogos manuais e de consoles você digita. Como nos outros campos, o que você digita vale mais que o automático; apague para voltar ao automático.
- **Horas jogadas.** Mostra o total automático. Se você digitar um valor, ele **substitui** o total. Apagar o campo volta ao automático. Zero é um valor válido.

### Tempo para zerar (HowLongToBeat)

No painel de cada jogo há o botão **⏱ Buscar tempo para zerar (HowLongToBeat)**. Ele procura o jogo no site [HowLongToBeat](https://howlongtobeat.com) e guarda os três tempos médios que a comunidade informa:

- **História:** só a campanha principal;
- **+ Extras:** a campanha com as missões extras;
- **100%:** fazer tudo.

Como funciona:

- **Só quando você clica.** Nada é buscado sozinho, nem no sync. O tempo fica guardado no seu banco, então você não precisa buscar de novo, e ele entra no arquivo de **exportação** e volta na importação.
- **Quando o nome bate, salva na hora.** Se o jogo achado tem o mesmo nome (ignorando coisas como "Deluxe Edition" ou "™") e nenhum outro tem, o tempo é salvo sem perguntar.
- **Quando há dúvida, você escolhe.** Se aparecem vários jogos parecidos (dois jogos com o mesmo nome, um nome diferente, expansões), o app lista as opções com o ano e os tempos, e só salva quando você clica em **Usar este**. Se nada aparece, dá para digitar outro nome na caixa e buscar de novo.
- **Buscar de novo** sempre mostra a lista para você escolher, sem trocar o que já estava salvo. **Remover** apaga o tempo guardado daquele jogo.
- **Alguns jogos não têm tempo.** Jogos só multiplayer, por exemplo, muitas vezes não têm tempo informado. O app guarda o jogo escolhido e avisa "sem tempos informados". O nome do jogo é um link para a página dele no site.

**Cuidados.** O HowLongToBeat **não tem API oficial**. O app faz o que a própria página faz (descobre onde fica a busca, pede um código temporário e pesquisa), então isso pode **parar de funcionar sem aviso** se o site mudar. Quando falhar, o app mostra uma mensagem e o resto continua normal. O uso é pessoal e pequeno (2 a 5 chamadas por busca, com intervalo entre elas), mas os termos do site não incentivam acesso automático, então use com moderação. Cada chamada aparece no terminal, como no sync.

### Capas

As capas vêm das próprias lojas: Steam, GOG e Epic. Se uma capa vier cortada, abra o jogo e escolha outra em **Capas disponíveis**. Se um jogo ficar sem capa, ou se você preferir outra, use a linha **Capa**: cole o link de uma imagem e clique em **Usar link**, ou use **Enviar arquivo** para mandar uma imagem do seu computador (PNG, JPG ou WebP, até 5 MB; o site [SteamGridDB](https://www.steamgriddb.com) tem boas capas). **Voltar à automática** desfaz a troca. Imagens enviadas ficam em `data/covers/`.

### Quando o agrupamento erra

Como a comparação é só pelo título, às vezes dois jogos diferentes são agrupados, ou o mesmo jogo fica separado.

- **Juntou jogos diferentes:** abra o jogo e clique em **Separar** na licença errada. Ela vira um card próprio. **Desfazer separação** agrupa de novo. Vale na hora, sem precisar de `sync`.
- **Não juntou o mesmo jogo:** crie o arquivo `data/aliases.json`, associando um título a outro:

  ```json
  { "Título em uma loja": "Título na outra loja" }
  ```

  Também vale uma lista de pares, se você achar mais fácil de ler:

  ```json
  [
    { "System Shock 2 (1999)": "System Shock 2: 25th Anniversary Remaster" },
    { "The Witcher 3: Wild Hunt": "The Witcher 3: Wild Hunt — Remastered" }
  ]
  ```

  **Para onde cada junção vai.** Em `"A": "B"`, o jogo A entra no grupo do jogo B, e o grupo continua sendo o de B: as tags, o status e as notas de B ficam. Cadeias funcionam (`"A": "B"` e `"B": "C"` juntam os três).

  **Um jogo principal com vários filhos** (por exemplo, um jogo base e as expansões que a Steam lista à parte): escreva o principal à esquerda com todos os outros, de um destes dois jeitos equivalentes:

  ```json
  {
    "Dawn of War - Anniversary Edition": [
      "Dawn of War - Dark Crusade",
      "Dawn of War - Winter Assault",
      "Dawn of War - Soulstorm"
    ]
  }
  ```

  ```json
  [
    { "Dawn of War - Anniversary Edition": "Dawn of War - Dark Crusade" },
    { "Dawn of War - Anniversary Edition": "Dawn of War - Winter Assault" },
    { "Dawn of War - Anniversary Edition": "Dawn of War - Soulstorm" }
  ]
  ```

  A regra é: **quando um título aparece à esquerda com vários outros, ele é o principal**. O grupo fica com o nome e as tags/status/notas dele, e os outros entram nele. (Um título só pode ter um destino por vez quando está sozinho: repetir `"A"` à esquerda apontando para vários vira "A é o principal".) As tags e o status que os jogos absorvidos já tinham não são somados ao do principal: continuam guardados, mas não aparecem enquanto estiverem juntos.

  O arquivo é lido a cada vez que a página carrega, então basta recarregar. Se ele estiver com erro (JSON inválido ou formato errado), o app avisa uma vez no terminal, ignora o arquivo e continua funcionando.

Tags, status, nota, anotações e ocultação ficam ligados ao grupo. Um card criado ao separar começa sem eles.

## Status, plataformas e tags

Na barra de filtros, cada seção (**Tenho em**, **Status** e **Tags**) tem estes controles (além do seletor de modo, explicado mais abaixo):

- **▾ (a seta ao lado do nome):** esconde ou mostra a seção, para deixar a barra mais curta. Uma seção escondida com filtros ligados avisa "2 filtros ativos", e os filtros continuam valendo. O programa lembra quais seções você deixou fechadas.
- **+ (só em Tenho em e Status):** cria um status ou uma plataforma nova. Você escolhe o nome e uma entre 10 cores. Um status novo aparece no painel de todos os jogos e nos filtros. Uma plataforma nova aparece nos filtros (mesmo sem jogos ainda) e na lista de "Adicionar jogo".
- **✎:** liga o modo de edição. Com ele ligado, clicar em um item **abre a edição** em vez de aplicar o filtro. Clique no ✎ de novo para voltar ao normal.

**Como combinar os filtros.** No começo de cada seção há um seletor com três modos. Ele diz o que acontece quando você marca mais de uma opção **naquela seção**:

| Modo                 | O que mostra                                              | Exemplo                                                                                                      |
| -------------------- | --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| **Todas** (o padrão) | só os jogos que têm **todas** as opções marcadas          | Steam + Switch: os jogos que você tem nas duas                                                               |
| **Qualquer uma**     | os jogos que têm **pelo menos uma** das marcadas          | Steam + Switch: tudo o que você tem em uma ou na outra. Jogado + Para jogar novamente: os dois grupos juntos |
| **Excluir**          | **esconde** os jogos que tenham qualquer uma das marcadas | marcar Steam: todos os jogos, menos os da Steam                                                              |

- Cada seção tem o seu modo, e as seções se combinam entre si (sempre "e"). Por exemplo: Tenho em em **Qualquer uma** com Steam e GOG, mais Status em **Excluir** com Abandonado, mostra os jogos da Steam ou da GOG que não foram abandonados.
- No modo **Excluir**, as opções marcadas ficam em vermelho e riscadas, para lembrar que estão sendo removidas. Uma seção fechada avisa, por exemplo, "2 excluídos".
- "Sem status" funciona nos três modos. Em **Todas** ele não se mistura com outros status (marcar outro troca a escolha); em **Qualquer uma** e **Excluir** pode ser marcado junto.
- Sem nenhuma opção marcada, o modo não muda nada. O programa lembra o modo de cada seção, mas não as opções marcadas.

**Status e plataformas.** Dá para trocar o nome e a cor de qualquer um, inclusive dos que já vêm com o programa. Os que vêm com o programa nunca somem: o botão **Restaurar padrão** devolve o nome e a cor originais.

- Um status criado por você só pode ser **excluído** se nenhum jogo o estiver usando (o programa avisa quantos usam). Trocar o nome de um status não tira ele dos jogos que já o tinham.
- Em uma plataforma, **Remover nome e cor** só tira o visual: os jogos dela continuam, com a cor cinza simples. Uma plataforma sua sem nenhum jogo pode ser **excluída**.
- Os nomes não podem se repetir (nem com letras maiúsculas diferentes) e têm até 30 caracteres.

**Tags.** No modo de edição, clicar em uma tag deixa **renomeá-la** em todos os jogos de uma vez. Se o novo nome já existir (mesmo escrito de outro jeito), o programa pergunta antes e junta as duas numa só, com a grafia que você digitou. As tags continuam sendo criadas no painel de cada jogo.

Os status e as plataformas que você criou ou renomeou vão no arquivo de **exportação** e voltam na importação.

## Exportar e importar

Os botões **Exportar** e **Importar**, no topo da página, servem para levar a sua organização de um computador para outro (uma vez, ao configurar um computador novo) ou para atualizar uma parte depois (por exemplo, só os jogos da Steam, ou só os "Para jogar").

**O que vai no arquivo** (um `.json`, que você pode abrir e ler):

- a sua organização de cada jogo: status, tags, nota, anotações, desenvolvedora, ano e horas **que você digitou**, datas, capa por link e se está oculto;
- os jogos que você adicionou à mão e as separações;
- as junções de títulos (`aliases.json`), se você deixar marcado.

**O que não vai:** os jogos que as lojas devolvem (cada computador os busca com o `sync`), valores automáticos (a desenvolvedora que a Steam informou, por exemplo), imagens de capa enviadas do computador (só links), e **nunca** senhas, tokens ou logins.

### Exportar

Escolha o que exportar e clique em **Baixar arquivo**:

- **Tudo.**
- **O que está na tela agora:** os jogos que a busca e os filtros da página mostram nesse momento.
- **Escolher por filtros:** por loja, por status e por tag. Dentro de um grupo vale qualquer um (Steam ou GOG); entre os grupos, todos (Steam **e** Para jogar). Os jogos manuais e as separações dos jogos escolhidos vão junto.

### Importar

1. Clique em **Importar** e escolha o arquivo.
2. A página mostra uma **prévia** do que vai acontecer (quantos campos novos, quantos conflitos, quais jogos manuais entram), sem gravar nada.
3. Escolha como tratar o que já existe aqui e clique em **Importar**. Antes de gravar, o app copia o banco, o `manual.json` e o `aliases.json` para `data/backups/before-import-DATA-HORA/`. A importação é tudo ou nada: se algo falhar no meio, nada fica pela metade.

| Modo                           | O que faz quando o jogo já tem dados aqui                            |
| ------------------------------ | -------------------------------------------------------------------- |
| **Preencher lacunas** (padrão) | Só grava o que está vazio aqui. Nunca sobrescreve o que você já fez. |
| **Unir**                       | Status e tags são somados. O resto só preenche lacunas.              |
| **Sobrescrever**               | O que vem no arquivo substitui o que você tem (pede confirmação).    |

Em todos os modos, **nada é apagado**: se o arquivo não traz um campo, o valor daqui fica como está. Um jogo só é ocultado, nunca reexibido. Uma junção de títulos que já tem destino aqui não muda (o conflito aparece na prévia). Jogos manuais que já existem (mesma loja e mesmo id, ou mesmo título) não são duplicados.

**A ordem não importa.** Você pode importar antes ou depois do `sync`: os dados de um jogo que ainda não chegou ficam guardados e aparecem sozinhos quando o `sync` trouxer o jogo.

**Computador novo, na prática:** instale o app, conecte as contas e rode o `sync` das lojas, e importe o arquivo (em qualquer ordem entre essas duas etapas).

**Limite:** o app não guarda a data em que cada dado foi alterado, então não existe "o mais recente vence". Por isso o modo padrão nunca sobrescreve. Para atualizar um computador com o que mudou no outro, exporte só a parte que mudou e importe em **Preencher lacunas** ou **Unir**.

**Para desfazer uma importação:** feche o app e copie de volta os arquivos da pasta de backup (`library.db`, `manual.json` e `aliases.json`) para a pasta `data/`.

## Testes

```bash
python -m unittest discover tests -v     # o servidor, os dados, as importações, a Epic simulada...
cd tests/ui && npm install && npm test   # a página de verdade conversando com o servidor de verdade (precisa do Node)
```

Os testes usam bancos e pastas temporários e nenhuma chamada à internet (o HowLongToBeat é imitado por um servidor falso).

## Onde ficam seus dados

Tudo o que é seu fica fora do controle de versão (`.gitignore`):

| Arquivo               | Conteúdo                                                                    |
| --------------------- | --------------------------------------------------------------------------- |
| `.env`                | chave da Steam e SteamID                                                    |
| `data/library.db`     | biblioteca, status, notas, reviews, datas, tags, jogos ocultos e separações |
| `data/gog_token.json` | token de login da GOG                                                       |
| `data/manual.json`    | sua lista manual                                                            |
| `data/covers/`        | imagens de capa que você enviou                                             |
| `data/aliases.json`   | junções manuais de títulos                                                  |
| `data/backups/`       | cópias feitas automaticamente antes de cada importação                      |

Se for compartilhar o projeto, **não envie esses arquivos**. Cada pessoa cria os próprios, seguindo os passos acima.

## Limitações

- **GOG e Epic usam caminhos não oficiais.** A GOG usa os mesmos endpoints do site e do cliente GOG Galaxy, e a Epic depende do Legendary. Isso funciona hoje, mas pode quebrar sem aviso se as lojas mudarem algo.
- **Battle.net não lista a conta inteira** na API pública, por isso é manual.
- **Jogos de outras fontes na Epic:** a listagem inclui jogos resgatados de terceiros, mas eles podem aparecer sem link para a loja.
- **Consoles (PlayStation, Switch, Xbox…) não têm integração:** as lojas de console não oferecem uma API que valha o risco para a sua conta. Adicione esses jogos à mão, pelo botão **+ Adicionar jogo** (escolha "Outra…" e digite, por exemplo, `playstation`).
- **Desenvolvedora** vem sozinha da Steam e da Epic. A GOG não informa isso na lista da biblioteca, então nos jogos da GOG e nos manuais você digita.
- **Ano de lançamento** vem sozinho da Steam e da GOG (na Steam, às vezes é o ano em que o jogo chegou à loja, quando ela não tem a data original; na GOG, algumas datas são imprecisas). A Epic, os jogos manuais e os de console não têm, e você digita.
- **Horas jogadas** só vêm sozinhas da Steam. Nos outros jogos, digite no campo **Horas jogadas**.

## Problemas comuns

| Sintoma                                                  | O que fazer                                       |
| -------------------------------------------------------- | ------------------------------------------------- |
| `steam: FAILED - Set STEAM_API_KEY and STEAM_ID in .env` | Crie e preencha o `.env` (veja a seção da Steam). |
| `Steam returned no games`                                | Deixe "Detalhes dos jogos" público no seu perfil. |
| `Not logged in to GOG`                                   | Rode `gamelibrary gog-login`.                     |
| `legendary failed (not logged in?)`                      | Rode `gamelibrary epic-login`.                    |
| `command not found: gamelibrary`                         | Ative o ambiente: `source .venv/bin/activate`.    |
| A página abre vazia                                      | Rode `gamelibrary sync` antes do `serve`.         |
