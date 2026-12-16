from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

User = get_user_model()


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class AuthTests(APITestCase):
    def register(self, **over):
        data = {'name': 'Ana Souza', 'email': 'Ana@Exemplo.com', 'password': 'senha-forte-123'}
        data.update(over)
        return self.client.post(reverse('users:register'), data, format='json')

    def test_cadastro_cria_usuario_e_inicia_sessao(self):
        res = self.register()
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data['email'], 'ana@exemplo.com')
        user = User.objects.get(username='ana@exemplo.com')
        self.assertNotEqual(user.password, 'senha-forte-123')  # senha com hash
        self.assertEqual(self.client.get(reverse('users:me')).status_code, 200)

    def test_cadastro_rejeita_email_duplicado(self):
        self.register()
        self.client.logout()
        self.assertEqual(self.register(email='ANA@exemplo.com').status_code, 400)
        self.assertEqual(User.objects.count(), 1)

    def test_cadastro_rejeita_senha_fraca_e_dados_invalidos(self):
        self.assertEqual(self.register(password='123').status_code, 400)
        self.assertEqual(self.register(email='nao-e-email').status_code, 400)
        self.assertEqual(self.register(name='  ').status_code, 400)
        self.assertEqual(User.objects.count(), 0)

    def test_login_logout_e_me(self):
        self.register()
        self.client.post(reverse('users:logout'))
        self.assertEqual(self.client.get(reverse('users:me')).status_code, 403)
        res = self.client.post(reverse('users:login'),
                               {'email': 'ana@exemplo.com', 'password': 'senha-forte-123'}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.client.get(reverse('users:me')).data['name'], 'Ana Souza')
        self.assertEqual(self.client.post(reverse('users:logout')).status_code, 204)
        self.assertEqual(self.client.get(reverse('users:me')).status_code, 403)

    def test_login_com_senha_errada(self):
        self.register()
        self.client.post(reverse('users:logout'))
        res = self.client.post(reverse('users:login'),
                               {'email': 'ana@exemplo.com', 'password': 'errada'}, format='json')
        self.assertEqual(res.status_code, 400)

    def test_logout_exige_login(self):
        self.assertEqual(self.client.post(reverse('users:logout')).status_code, 403)
