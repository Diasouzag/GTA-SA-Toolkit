# Texture Dictionary para PC

## Layout suportado

Texture Dictionary (22) contém um Struct com contagem e identificador de
dispositivo de 16 bits, Texture Native (21) e extensões. O leitor percorre
os limites com `rwcore`. Para D3D8 e D3D9, o Struct nativo contém plataforma,
filtros, dois nomes de 32 bytes, flags raster, campo de formato, dimensões,
profundidade, quantidade de níveis, tipo e propriedades de plataforma.
Seguem a paleta quando indicada e, para cada nível, um tamanho de 32 bits e
os bytes correspondentes. O leitor guarda posições e tamanhos dos níveis.

Em D3D9, o campo de formato pode ser um código D3D ou um FourCC, como DXT1.
O bit de alfa é uma declaração do cabeçalho. A inspeção opcional DXT1 conta
seletores transparentes nos blocos, respeitando os limites da imagem.
Em D3D8, o último byte indica a compressão e o campo de 32 bits anterior
às dimensões representa a declaração de alfa.

## Validação

O leitor rejeita dimensões nulas, plataformas não suportadas, cubemaps,
dados truncados e tamanhos que ultrapassam o chunk. Divergências de contagem
e estimativas de tamanho geram avisos. A estimativa sem compressão pressupõe
linhas compactas e pode divergir por alinhamento. Para DXT1 são usados blocos
de 8 bytes; DXT2–5 usam 16 bytes por bloco de 4 × 4.

Referências DFF são comparadas com nomes TXD sem diferenciar maiúsculas.
Resultados duplicados são ambíguos. Máscaras são pesquisadas separadamente.
Uma correspondência por nome não prova equivalência visual nem uso em execução.

## Fontes

- DragonFF, revisão `5a7c2f18d6ff9ac4e3424d552cfe404c931d039d`,
  [tipos e formatos](https://github.com/Parik27/DragonFF/blob/5a7c2f18d6ff9ac4e3424d552cfe404c931d039d/gtaLib/txd.py#L20-L74),
  [paleta e propriedades](https://github.com/Parik27/DragonFF/blob/5a7c2f18d6ff9ac4e3424d552cfe404c931d039d/gtaLib/txd.py#L517-L645),
  [leitura do dicionário](https://github.com/Parik27/DragonFF/blob/5a7c2f18d6ff9ac4e3424d552cfe404c931d039d/gtaLib/txd.py#L750-L850).
- librw, consultado em master sem revisão fixa confirmada,
  [D3D8 e paleta](https://github.com/aap/librw/blob/master/src/texture.cpp#L494-L559),
  [flags raster](https://github.com/aap/librw/blob/master/src/rwobjects.h#L260-L275).

## Limites

O leitor não exporta imagens nem decodifica pixels em RGBA. A inspeção
de transparência efetiva cobre DXT1; outros formatos expõem apenas flags.
Outras plataformas e cubemaps exigem layouts próprios.
