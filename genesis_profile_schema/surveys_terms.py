"""
genesis_profile_schema/surveys_terms.py — o que NUNCA se escreve num inquérito de satisfação (v0.1.232, 25 Dez 2026;
parecer `juridico/pareceres/2026-12-25-inqueritos-de-satisfacao-e-duvidas-em-conversas-de-saida.md`, A4, A11 e A13).

Quatro listas próprias, por razões diferentes:

  promo      promoção, prémio, produto ou avaliação pública: o inquérito passava a ser marketing (Lei 41/2004, art. 13.º-A)
  sensitive  pedir dados pessoais, sensíveis ou de identificação, ou credenciais, A QUEM RESPONDE
  worker     avaliar quem atendeu: um resultado por colaborador é controlo de desempenho (Código do Trabalho, art. 20.º)
  outcome    só depois de um pedido registado: ninguém o tratou ainda, por isso não se pergunta se ficou resolvido

Recusa-se o PEDIDO do dado («Qual é o seu nome?», «Indique o NIF»), nunca o nome de um serviço: «Foi fácil pedir o passaporte?» e
«Foi fácil marcar consulta no centro de saúde?» são perguntas normais (por isso não se usa a lista de `qualification_sensitive.py`).

São listas de bloqueio: não apanham tudo. As respostas são de escolha fechada (a única aberta é o comentário, com aviso), e quem
configura revê o texto. O core e o Studio importam ESTAS funções; o `PARITY_VECTOR` prende o que se recusa e o que se aceita.
"""

from __future__ import annotations

import re
from typing import Optional, Tuple

from .qualification_sensitive import normalized

PROMO, SENSITIVE, WORKER, OUTCOME = "promo", "sensitive", "worker", "outcome"
KINDS: Tuple[str, ...] = (PROMO, SENSITIVE, WORKER, OUTCOME)

_E = r"(?![a-z0-9])"          # fim de palavra (igual em Python e em JavaScript)
_W = r"(?:[a-z'-]+ )"

_PROMO = (
    r"descontos?" + _E, r"descuentos?" + _E, r"discounts?" + _E, r"rabatt", r"sconto", r"korting", r"(?:remise|reduction) de [0-9]",
    r"promoc(?:ao|oes)(?! d[aoe]s? )", r"promocion(?:es)?(?! de )", r"promotions?(?! of )" + _E, r"promozion[ei](?! del)",
    r"oferta especial", r"ofertas? exclusiv", r"special offer", r"exclusive offer", r"sonderangebot", r"offre speciale", r"offerta speciale",
    r"sorteio", r"sorteo", r"raffle", r"prize draw", r"giveaway", r"tirage au sort", r"verlosung", r"gewinnspiel", r"lotteria", r"loterij",
    r"premios?" + _E, r"prizes?" + _E, r"gewinnen sie", r"ganh(?:e|a|ar|em) (?:um|uma|ja|[0-9]|premio|pontos)", r"habilite-se", r"gan[ae] (?:un|una)" + _E,
    r"gagnez", r"win (?:a|an|one)" + _E, r"vinci" + _E, r"vince un", r"vales? de [0-9]", r"(?:um|o seu) vale" + _E, r"voucher", r"cup(?:ao|oes|on|ones)" + _E,
    r"coupons?" + _E, r"gutschein", r"buon[oi] (?:sconto|regalo|acquisto)", r"cashback", r"brindes?" + _E, r"regalo gratis", r"free gift", r"gratis ao",
    r"compre (?:ja|agora|mais)", r"buy now", r"jetzt kaufen", r"achetez", r"newsletter",
    r"(?:interessad[oa]|interesse) em (?:conhecer|comprar|adquirir|receber)", r"interested in (?:buying|our|receiving)",
    r"(?:conhec|descobr|experiment|saber mais sobre)[a-z]* " + _W + r"{0,3}(?:produt|oferta|novidade)", r"(?:discover|try|check out) our", r"decouvrez nos",
    # avaliação pública
    r"google", r"trustpilot", r"tripadvisor", r"facebook", r"instagram", r"tiktok", r"linkedin", r"app store", r"play store", r"booking\.com",
    r"avaliacao publica", r"public review", r"(?:avalie|classifique|pontue)-nos", r"rate us", r"review us", r"(?:leave|write) (?:us )?a review", r"bewerten sie uns",
    r"notez-nous", r"califiquenos", r"recensi(?:one|sci)", r"(?:[0-9]|cinco|five|cinq|funf|cinque|vijf) (?:estrelas|stars|estrellas|etoiles|sterne|stelle|sterren)",
    r"recomend[a-z]* (?:-nos )?a (?:um |uma )?(?:amig|familiar)", r"recommend us to",
)
_PROMO_AR = ("خصم", "جائزة", "سحب على", "قسيمة", "عرض خاص", "هدية", "قيمنا")

_ME = (r"(?:a sua|o seu|as suas|os seus|a tua|o teu|sua|seu|su|sus|tu|your|votre|vos|ihre?|ihren|dein|deine|la sua|il suo|il tuo|la tua|"
       r"uw|je|jouw)")
#: O dado que não se pede. Os nomes de serviços ficam de fora porque só se recusa com um pedido à frente.
_DATA = (r"(?:nome|apelido|nombre|apellido|name|surname|nom|prenom|naam|cognome|vorname|nachname|morada|direccion|domicilio|address|adresse|adres|"
         r"indirizzo|telefone|telemovel|telefono|phone|mobile|telephone|telefon|telefonnummer|telefoonnummer|contacto|contactos|contact|contatto|"
         r"email|e-mail|correo|courriel|idade|edad|age|alter|eta|leeftijd|data de nascimento|date of birth|fecha de nacimiento|geburtsdatum|"
         r"date de naissance|data di nascita|geboortedatum|nif|nipc|niss|dni|iban|numero|numbers?|passaporte|passport|pasaporte|"
         r"cartao de cidadao|identity card|cartao de credito|credit card|palavra-passe|palavra passe|password|contrasena|mot de passe|passwort|"
         r"wachtwoord|religiao|religion|religione|religio|crenca|etnia|ethnicity|raca|race|origem racial|nacionalidade|nationality|nacionalidad|"
         r"nationalite|nationalitat|nationaliteit|nazionalita|staatsangehorigkeit|partido|political|orientacao sexual|sexual orientation|"
         r"orientation sexuelle|sexuelle orientierung|orientamento sessuale|estado civil|marital status|salario|ordenado|rendimentos?|"
         r"sueldo|ingresos|income|salary|salaire|revenus?|gehalt|einkommen|stipendio|reddito|inkomen|doenca|enfermedad|disease|illness|"
         r"maladie|krankheit|malattia|ziekte|deficiencia|disability|diagnostico|diagnosis|medicacao|medication|profissao|sindicato)")
#: O início de uma frase: «Qual é o seu nome?» pede; «Sente que o seu contacto foi útil?» e «Was it easy to enter your address?» não.
_START = (r"(?:^|(?<=[.?!:;,\u00bf\u00a1(])|(?<=[.?!:;,(] )|(?<=^e )|(?<= e )|(?<=^y )|(?<= y )|(?<=please )|(?<=favor )|(?<=plait )|(?<=bitte )|(?<=- )|(?<=\u2013 )|(?<=\u2014 )|"
          r"(?<=could you )|(?<=can you )|(?<=would you )|(?<=respondermos )|(?<=contactad[oa] ))")
_ASK = _START + r"(?:qual|quais|que|cual|cuales|what|which|whats|what's|quel|quelle|quels|wat|welche|welches|welk|wie|was(?= (?:ist|sind|war) )|quale)"
_KIND_OF = (r"(?:(?:nome|numero|endereco|estado|data|numero de|number|full|first|last|family|home|postal|personal|current|primeiro|ultimo|atual|melhor|"
            r"nom|numero|nummer|nome) (?:de |do |of )?)")
#: Os imperativos que não se confundem recusam-se em qualquer sítio; «indique» (indiqué), «informe» (nome em espanhol) e o inglês só
#: onde uma frase começa.
_GIVE = r"(?:(?:deixe|escreva|diga|introduza|insira|preencha|escriba|introduzca|deje)|" + _START + (r"(?:indique|informe|enter|give|tell|provide|leave|write|"
         r"indiquez|donnez|ecrivez|laissez|geben sie|nennen sie|schreiben sie|inserisca|scriva|indichi|vul|geef|noteer))")
_ART = r"(?:-nos|us|we|o|a|os|as|um|the|le|la|les|il|lo|de|het|el|den|die|das|nous|uns|ons|in)"
_SENSITIVE = (
    _ASK + r" " + _W + r"{0,2}" + _ME + r" " + _KIND_OF + r"?" + _DATA + _E,
    _GIVE + r"(?:-nos)? (?:(?:aqui|abaixo|aca|here|below|ici|hier|qui) )?(?:" + _ART + r" ){0,2}(?:" + _ME + r" )?(?:" + _ART + r" ){0,1}" + _DATA + _E,
    r"(?:pode|podia|poderia|puede|podria|pouvez-vous|pourriez-vous|gostariamos de|gostavamos de|queriamos|nos gustaria|nous aimerions|konnen sie|puo) "
    r"(?:nos |-nos )?(?:indicar|dizer|dizer-nos|indicar-nos|saber|deixar|deixar-nos|dar|dar-nos|partilhar|decir|decirnos|dejar|indiquer|nous indiquer|donner|laisser|connaitre|dirci|indicare) "
    r"(?:qual e )?" + _ME + r" " + _KIND_OF + r"?" + _DATA + _E,
    # perguntas diretas
    r"como se chama", r"como te chamas", r"como se llama", r"what are you called", r"comment vous appelez", r"wie hei(?:ss|\u00df)en sie", r"come si chiama",
    r"hoe heet u", r"quant[oa]s anos (?:tem|tens)", r"que idade tem", r"cuantos anos tiene", r"how old are you", r"quel age avez", r"wie alt sind",
    r"quanti anni ha", r"hoe oud bent", r"onde (?:mora|vive|reside|trabalha)", r"donde vive", r"where do you (?:live|work)", r"ou habitez", r"wo wohnen sie",
    r"dove abita", r"waar woont", r"quanto (?:ganha|recebe por mes)", r"how much do you earn", r"(?:em quem|em que partido) vot", r"who did you vote",
    r"(?:tem|sofre de|tiene|padece|do you have|avez-vous|haben sie|ha|heeft u) " + _W + r"{0,2}(?:doenca|deficiencia|alergia|enfermedad|discapacidad|"
    r"disease|illness|disabilit|allerg|maladie|handicap|krankheit|behinderung|malattia|ziekte)",
    r"(?:esta|are you|etes-vous|sind sie|e) (?:gravida|embarazada|pregnant|enceinte|schwanger|incinta)", _ME + r" (?:estado de )?(?:saude|salud|sante|salute)" + _E,
    r"your health" + _E, r"ihre gesundheit", r"uw gezondheid", r"(?:e|es|are you|etes-vous) (?:catolic|muculman|musulman|muslim|catholic|judeu|jewish)",
    r"nome completo", r"full name", r"nombre completo", r"nom complet",
    _START + r"(?:que|quais os|quais|what|which|quels|welche|welke|quali) (?:medicament|remedios|medication|medicines|medicij|farmac)",
    _START + r"(?:esta|e|es|are you|etes-vous|sind sie|bent u) (?:doente|deficiente|enferm[oa]|discapacitad[oa]|ill|sick|disabled|malade|handicapee?|krank|"
    r"behindert|malat[oa]|disabile|ziek|gehandicapt)" + _E,
)
_SENSITIVE_AR = ("حالتك الصحية", "مرضك", "دينك", "ديانتك", "جنسيتك", "راتبك", "دخلك", "اسمك", "عنوانك", "هاتفك", "رقمك", "عمرك", "بريدك",
                 "كلمة المرور", "رقم الهوية", "أين تسكن")

_TECH = "|".join(rf"(?<=^{a} )tecnic{b}|(?<= {a} )tecnic{b}" for b, arts in (
    ("o", ("o", "do", "ao", "um", "pelo", "el", "del", "nosso", "este", "esse", "nuestro")), ("a", ("a", "da", "uma", "pela", "la", "nossa", "esta", "essa", "nuestra")), ("os", ("os", "dos", "aos", "pelos", "los", "nossos", "estes", "esses", "nuestros")),
    ("as", ("as", "das", "pelas", "las", "nossas", "estas", "essas", "nuestras"))) for a in arts)
#: «Informação PARA trabalhadores» é o público do serviço, não quem atende.
_NOT_AUDIENCE = "".join(rf"(?<!{w} )" for w in ("para", "para os", "para as", "para los", "for", "for the", "for our", "pour les", "fur", "per i", "voor"))
_ROLE = _NOT_AUDIENCE + (r"(?:" + _TECH + r"|funcionari[oa]s?|colaborador(?:a|es|as)?|empregad[oa]s?|trabalhador(?:a|es|as)?|operador(?:a|es|as)?|atendentes?|assistentes? humanos?|"
         r"colegas?|rececionistas?|empleados?|empleadas?|trabajador(?:a|es|as)?|employees?|staff(?: members?)?|colleagues?|operators?|clerks?|advis[oe]rs?|"
         r"representatives?|human agents?|receptionists?|employes?|employees?|conseillers?|conseilleres?|collegues?|mitarbeiter(?:in|innen)?|kolleg(?:e|en|in)|"
         r"dipendent[ei]|operator[ei]|collegh?[ai]|medewerkers?)")
_WORKER = (
    # avaliar a pessoa
    r"(?:avalia|avalie|classifica|classifique|simpatia|profissionalismo|desempenho|atencao|competencia|rate|rating|valora|evalua|notez|evaluez|bewert|valuta|beoordeel)"
    r"[a-z]* " + _W + r"{0,4}" + _ROLE + _E,
    _ROLE + r" " + _W + r"{0,3}(?:foi|foram|esteve|estava|ajud|atend|respond|explic|resolv|fue|fueron|was|were|helped|helpful|a ete|war|waren|e stat|was)" + _E,
    r"(?:was|were|is|did|how was|how were|war|waren|fue|a) (?:the|our|your|der|die|unser|unsere|el|la|notre|le) " + _ROLE + _E,
    # quem foi
    r"quem " + _W + r"{0,2}(?:atend|ajud|respond|tratou|falou)", r"com quem (?:fal|trat|cont)", r"(?:pessoa|alguem) que " + _W + r"{0,2}(?:atend|ajud|respond|trat)",
    r"nome d(?:e quem|a pessoa)", r"quien " + _W + r"{0,2}(?:atend|ayud)", r"con quien habl",
    r"who (?:helped|served|assisted|handled|answered)", r"who did you (?:speak|talk|deal)", r"person who (?:helped|served|assisted|handled)",
    r"(?<!ce )qui vous a (?:aide|servi|repondu|recu|accueilli|traite|assiste)", r"avec qui avez", r"wer hat (?:sie|ihnen)", r"mit wem", r"chi (?:l'ha|ti ha|vi ha|la ha)", r"con chi ha", r"met wie", r"wie heeft u geholpen",
)
_WORKER_AR = ("الموظف", "الموظفة", "الشخص الذي ساعدك", "من ساعدك", "مع من تحدثت")

_DONE = r"(?:resolvid|solucionad|concluid|tratad|decidid|deferid|aprovad|resuelt|solucionad|tramitad)"
_OUTCOME = (
    r"resolv(?:eu|emos|eram|ieron)", r"resolvio", r"solucion(?:o|ou|amos|aram|aron)" + _E, r"(?:foi|ficou|esta|estao|foram|ficaram|fue|quedo) " + _W + r"{0,2}" + _DONE, _DONE + r"[oa]s?\?",
    r"(?:did|have|has) (?:we|it|this|that) (?:solve|resolve|fix|sort)", r"(?:resolved|solved|fixed)" + _E, r"(?:request|issue|problem) " + _W + r"{0,2}(?:completed|handled|approved)",
    r"resolu(?:e|s|es)?" + _E, r"avons-nous (?:resolu|regle)", r"gel(?:o|oe)st", r"(?:konnten|haben) wir " + _W + r"{0,3}(?:losen|helfen|gelost)", r"risolt[oa]", r"opgelost",
    r"satisfeit[oa] com (?:a|o) (?:resposta ao pedido|decisao|resolucao|resultado)", r"(?:decisao|resultado) do (?:seu )?pedido",
)
_OUTCOME_AR = ("تم حل", "حلت", "حللنا")

#: Nomes próprios comuns (sem acentos): uma opção que seja só um deles pedia para escolher uma pessoa. O core usa-os também para
#: decidir que comentários não se mostram.
COMMON_FIRST_NAMES = frozenset("""
maria ana joao jose antonio manuel francisco luis paulo pedro carlos rui jorge miguel ricardo tiago nuno bruno andre diogo goncalo rafael
daniel david filipe hugo ines beatriz mariana carolina catarina sofia joana marta rita sara susana teresa helena isabel paula sandra
patricia claudia cristina fernanda fatima graca lurdes conceicao rosa clara leonor matilde margarida madalena francisca alice laura
fernando alberto alfredo armando artur augusto eduardo henrique joaquim marco mario martim mateus sergio simao tomas vasco vitor
victor afonso duarte gabriel guilherme gustavo leandro leonardo lucas marcelo mauricio renato roberto rodrigo samuel sebastiao xavier
adriana alexandra alexandre amelia andreia angela barbara bianca camila celia daniela diana elisa elsa emilia eva filipa gabriela
gloria irene iris julia juliana larissa leticia lidia ligia luciana lucia luisa manuela marina monica natalia olga olivia raquel regina
renata sonia tania tatiana telma vanessa vera veronica yara
john james robert michael william richard thomas charles mary jennifer linda elizabeth susan jessica sarah karen emma oliver george
harry jack peter paul anna lisa juan carmen dolores pilar javier alejandro alvaro pablo
jean pierre marie michel philippe nathalie isabelle sophie nicolas julien camille bernard hans klaus wolfgang jurgen stefan andreas petra
sabine monika giuseppe giovanni francesca luca matteo giulia chiara mohammed mohamed muhammad ahmed ali fatma aisha hassan omar yusuf
ibrahim khaled layla
""".split())


#: Também são palavras, lugares ou serviços («Muito clara», «Santuário de Fátima», «Marina»): sozinhos não dizem uma pessoa.
_ALSO_WORDS = frozenset("""clara rosa fatima marina gloria graca vera iris marco petra pilar conceicao lurdes dolores irene sofia regina angela
eva harry jack omar ali layla olga""".split())
_SURNAMES = frozenset("""silva santos ferreira pereira oliveira costa rodrigues martins jesus sousa fernandes goncalves gomes lopes marques alves almeida
ribeiro pinto carvalho teixeira moreira correia mendes nunes soares vieira monteiro cardoso rocha neves coelho cruz cunha pires ramos reis simoes
antunes matos fonseca machado araujo barbosa tavares lourenco castro figueiredo azevedo freitas magalhaes henriques guerreiro garcia martinez lopez
sanchez perez gonzalez rodriguez fernandez smith jones brown muller schmidt schneider dupont durand rossi""".split())
_PERSON_TITLE = re.compile(r"(?:(?:o|a) )?(?:sr|sra|dr|dra|eng|dona|senhor|senhora|mr|mrs|ms)\.?(?:[ao]\.?)? (?!d[aoe]s? )[a-z].*")
_TITLES = frozenset("o a os as um uma sr sra srs dr dra eng dona senhor senhora mr mrs ms el la le der die don da de do dos das e".split())


def _compile(terms):
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(terms) + r")")


def _compile_ar(terms):
    letter = "\u0621-\u064a"
    return re.compile(r"(?<![" + letter + r"])(?:[\u0648\u0641\u0628\u0643\u0644]?(?:\u0627\u0644)?|\u0644\u0644)(?:" + "|".join(re.escape(normalized(t)) for t in terms)
                      + r")(?![" + letter + r"])")


_RES = {PROMO: (_compile(_PROMO), _compile_ar(_PROMO_AR)), SENSITIVE: (_compile(_SENSITIVE), _compile_ar(_SENSITIVE_AR)),
        WORKER: (_compile(_WORKER), _compile_ar(_WORKER_AR)), OUTCOME: (_compile(_OUTCOME), _compile_ar(_OUTCOME_AR))}
#: A legenda de uma caixa que só diz o dado («Nome», «O seu contacto»).
_ONLY_DATA = re.compile(r"(?:" + _ME + r" )?" + _DATA + r"(?: completo| complet)?(?:(?:,| e| y| and| et| und| en| /) ?(?:" + _ME + r" )?" + _DATA + r")*[ :?*]*")
#: Um endereço no texto levava a pessoa para fora do inquérito (a ligação da reclamação tem campo próprio).
_LINK_RE = re.compile(r"https?:|www\.|(?<![a-z0-9])@[a-z0-9_]{2,}|[a-z0-9]@[a-z0-9]|(?<![a-z0-9.-])[a-z0-9-]{1,63}\.[a-z]{2,24}/|(?<![a-z0-9])[a-z0-9-]{2,63}\."
                      r"(?:pt|com|org|net|eu|es|fr|de|it|nl|uk|io|ai|gov|app|info|biz|me|ly|be|ch|br|co|shop|online|site|link)(?![a-z0-9])")
_MAX_SCAN = 2000


def _clean(text: str) -> str:
    return " ".join(normalized(str(text)[:_MAX_SCAN]).split())


def has_link(text: str) -> bool:
    return bool(_LINK_RE.search(_clean(text)))


def names_a_person(text: str) -> bool:
    """Uma opção que é SÓ o nome de uma pessoa («Joana», «a Joana», «Joana S.», «Dr. João Silva»). «Hospital São José» não é."""
    words = [w for w in re.findall(r"[a-z]+", _clean(text)) if w not in _TITLES]
    full = [w for w in words if len(w) > 1]
    if len(words) <= 4 and _PERSON_TITLE.fullmatch(_clean(text)):
        return True
    if not full or len(words) > 4 or full[0] not in COMMON_FIRST_NAMES or any(w not in COMMON_FIRST_NAMES and w not in _SURNAMES for w in full):
        return False
    return len(words) > 1 or full[0] not in _ALSO_WORDS


def refused_kind(text: str, *, after_request: bool = False, option: bool = False) -> Optional[str]:
    """A 1.ª lista que recusa este texto, ou None. `after_request`: também a do desfecho do pedido. `option`: uma opção de escolha,
    em que «Passaporte» é um serviço e não um pedido, e «Joana» é uma pessoa."""
    s = _clean(text)
    if option and names_a_person(text):
        return WORKER
    for kind in KINDS:
        if kind == OUTCOME and not after_request:
            continue
        if any(rx.search(s) for rx in _RES[kind]) or (kind == SENSITIVE and not option and _ONLY_DATA.fullmatch(s)):
            return kind
    return None


#: (texto, depois de um pedido?, lista que recusa ou None) — o MESMO vetor corre no core e no Studio.
PARITY_VECTOR = tuple(
    [(t, True, None) for t in (
        "Foi fácil fazer o pedido?", "Foi fácil marcar consulta no centro de saúde?", "Was it easy to make your request?",
        "War es einfach, die Anfrage zu stellen?", "هل كان تقديم الطلب سهلاً؟", "Foi fácil pedir o passaporte?", "Foi fácil pedir o cartão de cidadão?",
        "Foi fácil encontrar os apoios a trabalhadores independentes?", "Foi fácil candidatar-se ao concurso de habitação?",
        "Foi fácil indicar a sua morada?", "Foi fácil marcar exames de diagnóstico?", "Encontrou informação sobre medicamentos?",
        "Conseguiu concluir o pedido?", "Foi fácil comprar mais bilhetes?", "¿Fue fácil hacer la solicitud?", "Était-ce facile de faire la demande ?",
        "È stato facile fare la richiesta?", "Was het makkelijk om de aanvraag te doen?",
        "Was it easy to enter your address?", "Was your booking easy to make?", "Was it easy to find the form and enter your address?")]
    + [(t, False, None) for t in (
        "Encontrou o que procurava?", "As respostas foram claras?", "O que pode ser melhorado?", "Encontrou informação sobre a Segurança Social?",
        "Conseguiu inscrever os seus filhos?", "Que serviço procurava?", "Resolveu a sua dúvida?", "Programas de promoção da saúde",
        "Did you find our products easily?", "War unser Angebot verständlich?", "Molto buono", "Was the agent clear?", "Le langage employé était-il clair ?",
        "هل كانت رحلتك سهلة؟", "Muito difícil", "Comentário", "Comment", "Clareza das respostas", "Número de passos", "Hat Ihnen der Assistent geholfen?",
        "Was your address easy to enter?", "Sente que o seu contacto foi útil?", "Qual o seu motivo de contacto?", "As respostas técnicas foram claras?",
        "Como avalia a linguagem técnica?", "A informação para trabalhadores foi clara?", "Qu\u2019est-ce qui vous a plu ?", "Qu'est-ce qui vous a aidé ?",
        "A informação é clara?", "Indique o que falta no site")]
    + [(t, False, PROMO) for t in (
        "Responda e ganhe um vale de 10 €", "Ganha um vale!", "Avalie-nos no Google", "Classifique-nos com 5 estrelas", "Quer conhecer os nossos produtos?",
        "Leave us a Google review", "Participe no sorteio", "sor\u200bteio", "Win a voucher", "Gewinnen Sie einen Gutschein", "Buono sconto per lei", "الخصم", "الهدية", "Reserve em booking.com")]
    + [(t, False, SENSITIVE) for t in (
        "Como está a sua saúde?", "Tem alguma doença?", "Qual é a sua doença?", "Qual é a sua religião?", "Qual é o seu nome?", "Como se chama?",
        "Quantos anos tem?", "Onde mora?", "Qual é o seu contacto?", "Indique o NIF", "O seu contacto", "What is your nationality?", "Wat is uw naam?",
        "Qual è il suo indirizzo?", "Quel âge avez-vous ?", "Quel est votre nom ?", "Wie heißen Sie?", "Was ist Ihr Name?", "ما هو عمرك؟", "ما اسمك؟",
        "Que medicamentos toma?", "É deficiente?", "Está doente?", "Nome e telefone", "Escreva aqui o seu nome", "Por favor, indique o seu email",
        "Gostou? Qual é o seu nome?", "What is your full name?", "Comentário - deixe o seu email", "Comentário – indique o seu nome",
        "Se quiser ser contactado deixe o seu email", "Para respondermos indique o seu telefone", "Could you tell us your name?",
        "Can you leave your phone number?", "Pode indicar o seu nome?", "Gostaríamos de saber o seu nome", "¿Puede indicar su nombre?",
        "Pouvez-vous indiquer votre nom ?", "Qual é o seu número de telefone?")]
    + [(t, False, WORKER) for t in (
        "Como avalia o funcionário?", "Como avalia quem o atendeu?", "Quem atendeu foi simpático?", "O técnico foi simpático?", "Com quem falou?",
        "How was the employee?", "Was our colleague helpful?", "Who helped you?", "Qui vous a aidé ?", "A simpatia dos técnicos", "O nosso técnico foi simpático?", "Os nossos técnicos foram simpáticos?", "Este técnico foi simpático?",
        "Como avalia o nosso técnico?", "Wer hat Ihnen geholfen?", "هل كان الموظف لطيفا؟")]
    + [(t, True, OUTCOME) for t in (
        "O seu problema ficou resolvido?", "Resolveu o que precisava?", "Was your issue resolved?", "Did we solve your problem?",
        "O problema está solucionado?", "O pedido foi concluído?", "Votre problème est-il résolu ?", "Wurde Ihr Problem gelöst?", "¿Se solucionó su problema?")]
)

#: (opção, é uma pessoa?)
OPTION_VECTOR = tuple([(t, True) for t in ("Joana", "a Joana", "Joana S.", "Dr. João Silva", "Maria", "Rosa Silva", "Ana e Rui", "Sra. Ana Costa", "Dra. Sofia", "Sra. Fátima", "Sr. Vasconcelos")]
                      + [(t, False) for t in ("Muito clara", "Pouco clara", "Clara", "Santa Maria", "São João", "Hospital São José", "Fátima", "Rosa", "Marina",
                                              "Passaporte", "Rua Augusto", "Sim", "")])

__all__ = ["OPTION_VECTOR", "COMMON_FIRST_NAMES", "PROMO", "SENSITIVE", "WORKER", "OUTCOME", "KINDS", "PARITY_VECTOR", "has_link", "names_a_person", "refused_kind"]
