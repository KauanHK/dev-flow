---
descricao: "Formulário de criação ou edição, com validação, erro por campo e envio."
usa: []
---

# Formulário

## Problema

O usuário preenche dados e os envia. Sem um padrão, o rótulo some quando ele digita,
o erro aparece longe do campo, o envio dispara duas vezes e um erro do servidor
apaga tudo o que foi digitado.

## Layout

```
+------------------------------------+
| Título do formulário               |
+------------------------------------+
| Rótulo do campo *                  |
| [ campo                          ] |
| mensagem de erro, junto do campo   |
|                                    |
| Rótulo de outro campo              |
| [ campo                          ] |
+------------------------------------+
| [ Cancelar ]          [ Enviar ]   |
+------------------------------------+
```

## Comportamento

- **Rótulo e obrigatório:** o rótulo fica acima do campo, sempre visível. O campo
  obrigatório é marcado, e a legenda da marca aparece uma vez no formulário.
- **Validação:** a regra que o servidor tem é espelhada no formulário, com o mesmo
  limite (tamanho, faixa, formato), para avisar cedo. O servidor continua sendo quem
  decide: o formulário nunca confia só na própria conferência.
- **Erro:** a mensagem aparece junto do campo a que se refere, diz o que fazer, e o
  foco vai para o primeiro campo com erro. O erro que não é de um campo aparece no
  topo do formulário.
- **Carregando:** enquanto os dados do formulário carregam, ou enquanto ele envia, o
  botão de enviar fica desabilitado, com o motivo, e não aceita um segundo envio.
- **Vazio:** o campo opcional sem valor é aceito, e o obrigatório sem valor mostra a
  mensagem de campo obrigatório ao tentar enviar.
- **Sucesso:** o formulário fecha ou segue para a tela seguinte, e o usuário recebe o
  retorno do que foi salvo.
- **Perda:** o que foi digitado não se perde num erro do servidor nem de rede, e o
  usuário corrige e envia de novo. Sair com alteração não salva pede confirmação.

## Componentes

- Botão primário: envia o formulário, e é o único destaque da tela.
- Botão secundário: cancela e volta sem salvar.
- Campo com rótulo: texto, escolha ou data, com a mensagem de erro junto dele.

## Referência

- `<caminho/da/tela:linha>`: <a tela do projeto que segue este pattern.>
