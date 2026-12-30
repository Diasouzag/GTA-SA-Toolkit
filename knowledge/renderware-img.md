# Arquivos IMG de GTA San Andreas para PC

## Layout observado e suportado

O leitor reconhece a assinatura `VER2`, seguida por uma contagem de 32 bits
little-endian. Cada entrada ocupa 32 bytes. Contém offset em setores de 2048
bytes, dois campos de tamanho de 16 bits e nome de 24 bytes terminado por NUL.
O offset é relativo ao início do arquivo IMG. O primeiro tamanho é utilizado
quando o segundo é zero, como nos arquivos locais examinados.

Quando o segundo campo é diferente de zero, o leitor utiliza esse valor como
tamanho físico e emite aviso. Essa interpretação precisa de validação adicional
para arquivos que usem o campo. Entradas sobrepostas são sinalizadas. Entradas
fora do arquivo ou dentro do diretório são rejeitadas.

O formato antigo com diretório externo não é interpretado. A ausência da
assinatura VER2 é informada como formato não reconhecido.

## Uso

Abra o arquivo com `rb`, use `read_directory`, procure com `find` e passe
a entrada a `inspect_entry_dff` ou `inspect_entry_txd`. A leitura carrega
apenas a entrada selecionada em memória, com limite padrão de 128 MiB.
O primeiro chunk RenderWare é limitado pelo tamanho do seu cabeçalho, removendo
o preenchimento de setores para os inspectors. Conteúdo posterior ao primeiro
chunk é ignorado por essa interface. Não há extração ou reempacotamento.

`python -B -m tools.compare_peds ARQUIVO.img PEDS.ide male01` gera metadados
no terminal. `--reference-dff` compara um DFF de referência e `--sha256`
calcula hashes antes e depois.

## Fontes

- [Grand Theft Wiki, IMG Archive, versão 2](https://www.grandtheftwiki.com/IMG_Tool)
  descreve assinatura, diretório e setores.
- [gta-reversed, Directory.h](https://github.com/gta-reversed/gta-reversed/blob/master/source/game_sa/Directory.h#L11-L18)
  define os campos do registro de 32 bytes.
- [gta-reversed, Directory.cpp](https://github.com/gta-reversed/gta-reversed/blob/master/source/game_sa/Directory.cpp#L92-L110)
  mostra busca sem distinção de maiúsculas e uso do primeiro tamanho.
- [gta-reversed, Streaming.cpp](https://github.com/gta-reversed/gta-reversed/blob/master/source/game_sa/Streaming.cpp)
  documenta a lista de arquivos IMG e o sistema de streaming.
  As fontes do gta-reversed foram consultadas em master, sem revisão fixa confirmada.

Essas fontes são documentação comunitária e engenharia reversa independente.
Os testes sintéticos verificam o parser. A leitura de um arquivo instalado
verifica sua estrutura local, sem autenticar a origem comercial dos bytes.
