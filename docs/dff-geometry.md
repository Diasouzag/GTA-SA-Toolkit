# DFF Inspector — geometria e materiais

## Fontes

- DragonFF, revisão `5a7c2f18d6ff9ac4e3424d552cfe404c931d039d`,
  [`gtaLib/dff.py` linhas 1844–1916](https://github.com/Parik27/DragonFF/blob/5a7c2f18d6ff9ac4e3424d552cfe404c931d039d/gtaLib/dff.py#L1844-L1916)
  descreve a leitura de flags, UVs, triângulos e dados de morph.
- Mesmo arquivo, [linhas 147–166](https://github.com/Parik27/DragonFF/blob/5a7c2f18d6ff9ac4e3424d552cfe404c931d039d/gtaLib/dff.py#L147-L166)
  define tipos binários, incluindo a ordem dos campos de triângulos.
- Mesmo arquivo, [linhas 251–331](https://github.com/Parik27/DragonFF/blob/5a7c2f18d6ff9ac4e3424d552cfe404c931d039d/gtaLib/dff.py#L251-L331)
  descreve referências de textura e propriedades de material.
- librw, [`src/geometry.cpp` linhas 117–177](https://github.com/aap/librw/blob/master/src/geometry.cpp#L117-L177)
  e [linhas 719–753](https://github.com/aap/librw/blob/master/src/geometry.cpp#L719-L753)
  mostram múltiplos morph targets e referências compartilhadas de materiais.
  A consulta foi feita em `master`, sem revisão fixa confirmada para esses arquivos.
- Mesmo arquivo, [linhas 861–897](https://github.com/aap/librw/blob/master/src/geometry.cpp#L861-L897)
  descreve os campos do material e a condição de versão para propriedades de superfície.

São implementações independentes. As interpretações foram adaptadas para este
projeto e ainda precisam de validação por execução dos testes e em assets reais.

## Geometria

O leitor usa `rwcore` para localizar o Struct, a Material List e os limites
dos chunks. Lê flags e contagens de triângulos, vértices e morph targets.
Quando há dados convencionais, percorre cores pré calculadas, se presentes,
camadas UV, triângulos e cada morph target. As posições e normais são opcionais
em cada target. A ordem no arquivo dos quatro inteiros de 16 bits de um
triângulo é segundo vértice, primeiro vértice, índice de material e terceiro
vértice. A interface retorna os vértices na ordem primeiro, segundo e terceiro.

A caixa delimitadora usa os mínimos e máximos das coordenadas presentes. A
caixa da geometria engloba todos os targets com posições. Não inclui
transformações de frames. Sem posições disponíveis, o resultado é `None`.

## Materiais

A lista resolve referências a slots anteriores. Cada material expõe flags,
cor RGBA, indicação de textura e propriedades de superfície quando presentes.
As propriedades de superfície seguem a ordem ambiente, especular e difusa.
O nome e a máscara vêm dos dois chunks String da referência Texture. Os bytes
de nomes são interpretados como UTF-8 com `surrogateescape` para preservar
bytes não decodificáveis. A correspondência com um TXD não é verificada.

## Limites

Geometria nativa é rejeitada explicitamente. O suporte cobre Clump com
Geometry List, estruturas convencionais e referências básicas de material.
Extensões de material e pixels de TXD não são decodificados. HAnim, Skin e
Bin Mesh são descritos na [base técnica](../knowledge/renderware-rigging.md).
As contagens e tamanhos são limitados pelos parâmetros `max_records` e
`max_bytes`. Índices inválidos, dados truncados e bytes excedentes em Structs
interpretados geram `DffError`. A validade de animações e a renderização no
jogo permanecem fora do escopo.
