# Validação de pedestres

## Uso

Na raiz do projeto, execute o comando com seus próprios arquivos.

```text
python -B -m pedestrian_validator --dff personagem.dff --txd personagem.txd
```

Para comparar com uma amostra local, acrescente `--baseline-img arquivo.img
--baseline-models nome1 nome2`. Os nomes devem corresponder às entradas DFF
e TXD do IMG. Também é possível validar uma entrada com `--img arquivo.img
--model nome --txd-name nome_txd`. A saída JSON vai para o terminal.

## Categorias

- `structural_error` identifica falhas de leitura ou dados inválidos, como
  referências fora de limites ou transformações não finitas.
- `warning` sinaliza pontos para revisão, como pesos inconsistentes,
  correspondências ausentes, topologia suspeita ou matrizes divergentes.
- `sample_difference` descreve diferenças em contagens, hierarquia ou
  texturas frente à amostra escolhida. Esses valores não são limites do motor.
- `info` registra contagens, uso de vértices e dispersão de matrizes.

`complete` indica se as partes principais puderam ser avaliadas. Mesmo um
relatório completo não comprova compatibilidade em execução. O código de saída
é zero quando a avaliação foi completa e não houve erro estrutural.
Avisos e diferenças continuam presentes no relatório.

## Critérios e limites

A topologia é medida por índices. Costuras UV e normais podem criar bordas
aparentes. Faces de área exatamente zero, duplicadas ou bordas com mais de
duas faces geram aviso. A ausência de aviso não garante uma malha adequada.

O produto de cada matriz Skin pela transformação acumulada do frame é
comparado ao primeiro produto. A tolerância padrão de 0,0001 é uma heurística
numérica configurável na API. Diferenças de espaços de coordenadas podem
produzir resultados distintos. A validação não executa animações.

O suporte acompanha os limites dos leitores DFF/TXD existentes. A comparação
usa nomes de textura sem diferenciar maiúsculas. Arquivos nativos de plataforma
não suportada e cubemaps exigem investigação específica.
