# Notas técnicas do núcleo

## Fontes consultadas

- DragonFF, revisão `5a7c2f18d6ff9ac4e3424d552cfe404c931d039d`,
  [`gtaLib/dff.py` linhas 88–130](https://github.com/Parik27/DragonFF/blob/5a7c2f18d6ff9ac4e3424d552cfe404c931d039d/gtaLib/dff.py#L88-L130)
  para identificadores de chunks.
- Mesmo arquivo, [linhas 147–166](https://github.com/Parik27/DragonFF/blob/5a7c2f18d6ff9ac4e3424d552cfe404c931d039d/gtaLib/dff.py#L147-L166)
  para os três inteiros do cabeçalho e tipos estruturados.
- Mesmo arquivo, [linhas 223–245](https://github.com/Parik27/DragonFF/blob/5a7c2f18d6ff9ac4e3424d552cfe404c931d039d/gtaLib/dff.py#L223-L245)
  para o identificador de biblioteca e a decodificação de versão.
- librw, [`src/clump.cpp` linhas 140–216](https://github.com/aap/librw/blob/master/src/clump.cpp#L140-L216)
  para a sequência de frames, geometrias e atomics.
- librw, [`src/geometry.cpp` linhas 117–159](https://github.com/aap/librw/blob/master/src/geometry.cpp#L117-L159)
  para a distinção entre dados estruturados e contêineres.

O histórico consultado de librw indicou `4c8cab66bb768717169505396d8e9ee5ac885b7b`.
Os arquivos foram consultados em `master` e a leitura na revisão fixa não foi
confirmada. DragonFF e librw são implementações independentes, não uma
especificação oficial da Rockstar.

## Decisões

O cabeçalho tem tipo, tamanho do payload e identificador de biblioteca em três
inteiros de 32 bits little-endian. A versão é decodificada do identificador,
com caminho legado quando a metade superior é zero.

Somente os tipos em `CONTAINERS` são percorridos como sequências de chunks.
`Struct`, strings e plugins permanecem opacos. Em particular, o núcleo não
interpreta bytes arbitrários de um plugin como cabeçalhos. O dicionário PI
fica opaco até seu layout ser tratado especificamente.

Cada filho deve caber inteiramente no payload do pai. Cabeçalhos incompletos,
payloads além dos limites e limites configurados de profundidade ou quantidade
geram erro. A leitura estrutural não confirma a validade semântica de um DFF
ou TXD e não interpreta materiais, HAnim, Skin ou raster.
