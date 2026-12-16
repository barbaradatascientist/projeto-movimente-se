from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie


@ensure_csrf_cookie  # entrega o cookie de CSRF que o JavaScript envia nas requisições de escrita
def home(request):
    return render(request, 'core/index.html')
