from django.test import TestCase


class HomeTests(TestCase):
    def test_home_renderiza_e_envia_cookie_csrf(self):
        res = self.client.get('/')
        self.assertEqual(res.status_code, 200)
        self.assertIn('csrftoken', res.cookies)
