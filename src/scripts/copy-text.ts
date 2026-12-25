/** 콘솔 기록은 명령만 바로 붙여 넣을 수 있게 줄 앞의 프롬프트를 뺀다 */
export const copyText = (code: string, lang?: string): string =>
  /^(console|shellsession|shell-session)$/.test(lang ?? "") ? code.replace(/^[$%] /gm, "") : code;
