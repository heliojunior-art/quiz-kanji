from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from .models import Kanji, Alternativa, Resposta, QuizSession
from django.db import transaction
from django.core.paginator import Paginator
from django.db.models import Q
import random

NIVEIS_VALIDOS = ("N5", "N4", "N3", "N2", "N1")
QUANTIDADES_VALIDAS = (10, 20, 30)


# -------------------------------
# HOME
# -------------------------------
def home(request):
    return render(request, "home.html")


# -------------------------------
# MENU – Criar Quiz
# -------------------------------
def menu(request):
    historico_ids = request.session.get("meu_historico_ids", [])
    historico = QuizSession.objects.filter(id__in=historico_ids).order_by("-id")[:5]

    if request.method == "POST":
        nivel = request.POST.get("nivel")

        try:
            quantidade = int(request.POST.get("quantidade", 0))
        except (TypeError, ValueError):
            quantidade = 0

        kanjis = list(Kanji.objects.filter(nivel=nivel))

        if nivel not in NIVEIS_VALIDOS or quantidade not in QUANTIDADES_VALIDAS or not kanjis:
            return render(request, "menu.html", {
                "erro": "Selecione um nível válido e uma quantidade de questões.",
                "historico": historico,
            })

        if len(kanjis) < quantidade:
            quantidade = len(kanjis)
        ordem_kanjis = random.sample([k.id for k in kanjis], quantidade)

        quiz = QuizSession.objects.create(
            nivel=nivel,
            quantidade=quantidade,
            acertos=0,
            ordem_kanjis=ordem_kanjis
        )

        # Amarra o quiz à sessão de quem criou (evita acessar quiz de outra pessoa pela URL)
        request.session["quiz_ativo_id"] = quiz.id

        return redirect("quiz_pergunta", **{"quiz_id": quiz.id, "questao": 1})

    return render(request, "menu.html", {"historico": historico}) # fallback


# -------------------------------
# PERGUNTA DO QUIZ
# -------------------------------
def quiz_pergunta(request, quiz_id, questao):
    quiz = get_object_or_404(QuizSession, id=quiz_id)

    if request.session.get("quiz_ativo_id") != quiz.id:
        return redirect("menu")

    if questao < 1:
        return redirect("quiz_pergunta", quiz_id=quiz.id, questao=1)

    if questao > quiz.quantidade:
        return redirect("quiz_final", quiz_id=quiz.id)

    kanji_id = quiz.ordem_kanjis[questao - 1]
    kanji = get_object_or_404(Kanji, id=kanji_id)
    key = str(kanji.id)

    if not quiz.ordem_alternativas:
        quiz.ordem_alternativas = {}
        quiz.save()

    if key not in quiz.ordem_alternativas:
        alternativas = list(Alternativa.objects.filter(kanji=kanji))

        if not alternativas:
            campos = [
                (kanji.correta, True),
                (kanji.alternativa1, False),
                (kanji.alternativa2, False),
                (kanji.alternativa3, False),
            ]
            for texto, correta in campos:
                if texto:
                    Alternativa.objects.create(kanji=kanji, texto=texto, correta=correta)

        alternativas = list(Alternativa.objects.filter(kanji=kanji))
        random.shuffle(alternativas)
        quiz.ordem_alternativas[key] = [a.id for a in alternativas]
        quiz.save()

    ids = quiz.ordem_alternativas[key]
    alternativas = list(Alternativa.objects.filter(id__in=ids))
    alternativas.sort(key=lambda x: ids.index(x.id) if x.id in ids else 0)

    resposta = Resposta.objects.filter(quiz_id=quiz.id, kanji_id=kanji_id).first()
    selecionada = resposta.alternativa.id if resposta else None

    return render(request, "quiz.html", {
        "quiz": quiz,
        "kanji": kanji,
        "alternativas": alternativas,
        "selecionada": selecionada,
        "questao_atual": questao,
        "total": quiz.quantidade,
        "resposta": resposta,
    })


# -------------------------------
# REGISTRAR RESPOSTA
# -------------------------------
@transaction.atomic
def responder(request, quiz_id, kanji_id):
    if request.method != "POST":
        return redirect("menu")

    quiz = QuizSession.objects.select_for_update().get(id=quiz_id)

    if request.session.get("quiz_ativo_id") != quiz.id:
        return redirect("menu")

    kanji = get_object_or_404(Kanji, id=kanji_id)

    alternativa_id = request.POST.get("alternativa")
    questao = int(request.POST.get("questao", 1))

    if not alternativa_id or alternativa_id == "None":
        return redirect("quiz_pergunta", quiz_id=quiz.id, questao=questao)

    alternativa = get_object_or_404(Alternativa, id=int(alternativa_id))

    resposta, created = Resposta.objects.update_or_create(
        quiz=quiz,
        kanji=kanji,
        defaults={"alternativa": alternativa, "correta": alternativa.correta}
    )

    if alternativa.correta and created:
        quiz.acertos += 1
        quiz.save()

    if 'proximo' in request.POST:
        questao += 1
        if questao > quiz.quantidade:
            if quiz.finalizado_em is None:
                quiz.finalizado_em = timezone.now()
                quiz.acertos = quiz.respostas.filter(correta=True).count()
                quiz.save()
                historico_ids = request.session.get("meu_historico_ids", [])
                if quiz.id not in historico_ids:
                    historico_ids.append(quiz.id)
                    request.session["meu_historico_ids"] = historico_ids
            return redirect("quiz_final", quiz_id=quiz.id)
        return redirect("quiz_pergunta", quiz_id=quiz.id, questao=questao)

    if 'anterior' in request.POST:
        questao -= 1
        if questao < 1:
            questao = 1
        return redirect("quiz_pergunta", quiz_id=quiz.id, questao=questao)

    return redirect("quiz_pergunta", quiz_id=quiz.id, questao=questao)


# -------------------------------
# PARAR QUIZ
# -------------------------------
def parar_quiz(request, quiz_id):
    quiz = get_object_or_404(QuizSession, id=quiz_id)

    if request.session.get("quiz_ativo_id") == quiz.id:
        del request.session["quiz_ativo_id"]

    quiz.respostas.all().delete()
    return redirect("menu")


# -------------------------------
# RESULTADO FINAL
# -------------------------------
def quiz_final(request, quiz_id):
    quiz = get_object_or_404(QuizSession, id=quiz_id)

    respostas = quiz.respostas.select_related("kanji", "alternativa")

    resumo = []
    for r in respostas:
        correta_obj = r.kanji.alternativas.filter(correta=True).first()
        correta_texto = correta_obj.texto if correta_obj else None
        resumo.append({
            "kanji": r.kanji,
            "escolhida": r.alternativa,
            "correta_texto": correta_texto,
            "acertou": r.correta,
            "respondido_em": r.respondido_em,
        })

    tempo_raw = quiz.tempo_total()
    if tempo_raw:
        total_segundos = int(tempo_raw.total_seconds())
        horas, resto = divmod(total_segundos, 3600)
        minutos, segundos = divmod(resto, 60)
        tempo_formatado = f"{horas:02d}:{minutos:02d}:{segundos:02d}"
    else:
        tempo_formatado = "00:00:00"

    return render(request, "resultado.html", {
        "quiz": quiz,
        "respostas": respostas,
        "resumo": resumo,
        "tempo": tempo_formatado,
        "porcentagem": quiz.porcentagem(),
    })


# -------------------------------
# BIBLIOTECA DE KANJIS
# -------------------------------
def kanji_list(request):
    nivel = request.GET.get("nivel", "")
    busca = request.GET.get("q", "").strip()
    page_number = request.GET.get("page", 1)

    kanjis = Kanji.objects.all()

    if nivel:
        kanjis = kanjis.filter(nivel=nivel)

    if busca:
        kanjis = kanjis.filter(
            Q(kanji__icontains=busca) |
            Q(leitura__icontains=busca) |
            Q(significado__icontains=busca)
        )

    kanjis = kanjis.order_by("id")
    paginator = Paginator(kanjis, 30)
    page_obj = paginator.get_page(page_number)

    return render(request, "biblioteca.html", {
        "kanjis": page_obj,
        "page_obj": page_obj,
        "nivel_selecionado": nivel,
        "termo_busca": busca,
    })