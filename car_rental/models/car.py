from odoo import models, fields, api

class Car(models.Model):
    _name = 'car_rental.car' # convension name we will follow in model name "module.model" ex. "car_rental.car"