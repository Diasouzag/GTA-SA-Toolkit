# GTA SA Toolkit

Toolkit independente para examinar arquivos locais e desenvolver assets originais para **GTA San Andreas clássico de PC**. O projeto não tem afiliação com a Rockstar Games e não distribui arquivos do jogo, mods, pesos de modelos ou ferramentas de terceiros.

## Recursos

- **RenderWare e DFF** — inspeção de chunks, geometria, UVs, materiais, frames, HAnim e Skin.
- **TXD** — leitura de metadados, comparação com as referências de textura do DFF e escrita experimental de texturas PC.
- **IMG** — inspeção de diretórios VER2 e leitura seletiva de entradas em memória.
- **IFP** — leitor experimental de pacotes ANP3 com rotação e translação. A reprodução de animações nativas ainda não faz parte da versão.
- **Validação de pedestres** — relatórios de estrutura, skinning e correspondência DFF/TXD. A validação estrutural não comprova o comportamento com animações do jogo.
- **Ferramentas experimentais** — pós-processamento, retopologia e rigging em Blender, além de fontes de diagnóstico CLEO. Consulte [requisitos e limites](docs/tools.md).

## Como usar

Abra um terminal na raiz de uma cópia do repositório. Os parsers, o validador e os testes usam **Python 3.11 ou posterior** e a biblioteca padrão. O núcleo pode ser usado diretamente, sem instalação.

```text
python -B -m unittest discover -s tests
python -B -m txd_inspector arquivo.txd --dff modelo.dff
python -B -m pedestrian_validator --dff modelo.dff --txd arquivo.txd
```

Os testes usam fixtures sintéticas. Nos comandos de inspeção, forneça os caminhos para arquivos locais que tenha autorização para usar. Consulte as [notas do formato RenderWare](docs/format-notes.md), [geometria DFF](docs/dff-geometry.md) e [critérios de validação](knowledge/pedestrian-validation.md).

A cobertura depende da versão e da plataforma do asset. Geometrias nativas e variantes fora dos layouts implementados podem ser rejeitadas. Os leitores são somente leitura e os escritores experimentais devem receber um destino separado da instalação do jogo.
