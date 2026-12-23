import { createServer } from 'node:http'

const INVENTED = 'You must pay Rs 9999 today because the supplier is angry.'

function answerTo(question) {
  if (question.fields) return Object.fromEntries(Object.entries(question.fields).map(pickColumn))
  const { statements } = question
  const isForSupplier = statements.some((text) => /please/i.test(text))
  return { text: isForSupplier ? statements.join(' ') : INVENTED }
}

function pickColumn([name, { possible }]) {
  const column = name === 'item_code' ? possible[0] : 'none'
  return [name, { reason: 'The header sounds like an item code.', column }]
}

const server = createServer(async (request, response) => {
  let text = ''
  for await (const part of request) text += part
  const question = text ? JSON.parse(JSON.parse(text).messages[1].content) : { statements: [] }
  response.setHeader('Content-Type', 'application/json')
  response.end(JSON.stringify({ done_reason: 'stop', message: { content: JSON.stringify(answerTo(question)) } }))
})
server.listen(Number(process.argv[2]), '127.0.0.1')
