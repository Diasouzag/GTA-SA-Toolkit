# Frames, HAnim, Skin e Bin Mesh

## Escopo

Layouts convencionais RenderWare não nativos usados pelo leitor para PC.
Os formatos são derivados de implementações públicas independentes. A aplicação
ao GTA San Andreas deve ser validada com arquivos de cada versão e exportador.
Os resultados específicos de modelos ficam nas notas locais de pesquisa.

## Estruturas

- Frame List contém um Struct com contagem e registros de 56 bytes. Cada registro
  contém nove floats da base de rotação, três da posição local, índice assinado
  do frame pai e flags. `-1` indica ausência de pai. As Extension seguintes
  correspondem aos frames na ordem da lista. O plugin de nome 39056126 é opcional.
- HAnim (286) contém versão, ID do osso do frame e contagem de nós. Quando há
  nós, seguem flags, tamanho de keyframe e registros de ID, índice e flags.
  O ID identifica o osso; o índice da tabela e o índice do frame são espaços
  distintos. A associação candidata usa IDs para localizar frames.
- Skin (278) convencional inicia com quatro bytes de cabeçalho. Na variante
  moderna seguem os índices de ossos usados, quatro índices de 8 bits por
  vértice, quatro pesos float por vértice e matrizes de 64 bytes por osso.
  Quando a contagem de ossos usados é zero, o leitor usa a variante antiga,
  com um marcador de quatro bytes antes de cada matriz. O leitor preserva o
  trailer de Skin Split quando presente e reconhece seu cabeçalho.
- Bin Mesh (1294) convencional contém flags, quantidade de lotes e total de
  índices. Cada lote tem contagem, índice de material e índices de 32 bits.
  Flags 0 e 1 indicam lista e strip respectivamente. Em strips, triângulos
  degenerados são ignorados na comparação. O leitor compara material e
  conjuntos de três índices sem validar a orientação.

## Matrizes e limitações

O leitor preserva os 16 floats de cada matriz Skin. Para composição afim,
utiliza as três primeiras colunas e substitui a coluna de flags/padding por
`(0, 0, 0, 1)`. A função `frame_world_matrices` compõe matrizes locais com
as dos pais na convenção de vetores linha. A comparação de uma matriz Skin
com o inverso da transformação de repouso depende de espaços de coordenadas
compatíveis. Um resíduo não nulo exige investigação contextual.

Os pesos não são renormalizados. A contagem considera valores diferentes de
zero, inclusive valores pequenos. O limite de tolerância para soma é 0,0001.
Formatos nativos de plataforma, animações e Skin legado ligado a Atomic não
são decodificados. A validade no jogo não foi testada.

## Fontes

- DragonFF, revisão `5a7c2f18d6ff9ac4e3424d552cfe404c931d039d`,
  [frames e HAnim](https://github.com/Parik27/DragonFF/blob/5a7c2f18d6ff9ac4e3424d552cfe404c931d039d/gtaLib/dff.py#L616-L715),
  [Skin](https://github.com/Parik27/DragonFF/blob/5a7c2f18d6ff9ac4e3424d552cfe404c931d039d/gtaLib/dff.py#L790-L968),
  [Bin Mesh](https://github.com/Parik27/DragonFF/blob/5a7c2f18d6ff9ac4e3424d552cfe404c931d039d/gtaLib/dff.py#L1935-L1958).
- librw, consultado em master, revisão fixa não confirmada nesta consulta,
  [HAnim](https://github.com/aap/librw/blob/master/src/hanim.cpp#L238-L266),
  [Skin e split](https://github.com/aap/librw/blob/master/src/skin.cpp#L70-L159),
  [Bin Mesh](https://github.com/aap/librw/blob/master/src/geoplg.cpp#L91-L150).

## Verificação

Os testes em `tests/test_dff_rigging.py` usam bytes sintéticos. A validação
com o modelo modificado foi feita em modo `rb`, com SHA-256 antes e depois.
Outros arquivos e versões ainda precisam de validação independente.
