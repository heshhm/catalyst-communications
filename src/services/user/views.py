from django.shortcuts import render

from django.views import View
class UserDashboardView(View):
    template_name = "user/dashboard.html"

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name)


class VerifySessionView(View):
    template_name = "user/step_1_document.html"
    # template_name = "user/step_2_selfie.html"
    # template_name = "user/session_intro.html"
    # template_name = "user/session_error.html"

    def get(self, request, token, *args, **kwargs):
        context = {"token": token}
        return render(request, self.template_name, context)

