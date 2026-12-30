# Ferramentas opcionais

O núcleo e a suíte sintética funcionam sem GTA, Blender e pacotes Python externos. As ferramentas nesta tabela são opcionais e não acompanham o código.

| Componente externo | Uso |
| --- | --- |
| Blender e DragonFF | Importação, exportação DFF/COL, inspeção visual, retopologia e rigging experimental. Os scripts usam bpy e, em alguns casos, NumPy do Blender. |
| TripoSR, PyTorch CPU, PyMCubes, Pillow e demais pacotes | Inferência local. O perfil experimental Windows CPython 3.11 está em tools/generation/triposr-win311.in. A receita contém versões diretas e não substitui um lock de todas as transitivas. |
| NumPy, trimesh e Pillow | Medição e montagem das comparações de geração. |
| Sanny Builder e runtime CLEO | Compilação e execução opcionais das fontes de diagnóstico. A auditoria do bytecode recebe as definições SA como argumento. |
| Mod Loader | Testes manuais de assets na instalação do usuário. |

Obtenha cada componente separadamente nas respectivas fontes e siga sua licença. [Blender](https://www.blender.org/download/) · [DragonFF](https://extensions.blender.org/add-ons/dragonff/) · [TripoSR](https://github.com/VAST-AI-Research/TripoSR) · [PyTorch](https://pytorch.org/) · [Sanny Builder](https://sannybuilder.com/) · [CLEO](https://cleo.li/) · [Mod Loader](https://github.com/thelink2012/modloader)

Selecione a raiz do seu laboratório pela variável GTA_SA_TOOLKIT_LAB, ou execute a partir dessa raiz. O pipeline experimental espera Tools/TripoSR com source, env, weights e dino provisionados localmente e grava em Output/ExperimentosAtivos. GTA_SA_TOOLKIT_BLENDER_ROOT e GTA_SA_TOOLKIT_BLENDER_EXE aceitam caminhos de uma instalação própria. A execução por CPU e o monitor de memória desse pipeline foram desenvolvidos para Windows.

Os scripts de bpy são executados pelo Blender em modo background, com os argumentos depois de --. Use --help nos scripts que oferecem CLI, como postprocess_object.py e retopo_human.py. O perfil de exportação exige o DragonFF habilitável no ambiente isolado. A validação de rigging usa uma referência DFF fornecida pelo usuário. Nenhum DFF de referência acompanha o toolkit.

Exemplo de inspeção comparativa com arquivos locais.

```text
python -B -m pedestrian_validator --img exemplo.img --model modelo --txd-name textura
```

As fontes CLEO são experimentais. Consulte as assinaturas de opcodes no ambiente local de compilação. Os resultados da validação não garantem carregamento, colisão ou deformação em jogo.
