from datetime import date, timedelta

from psycopg2 import IntegrityError

from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestVehicleAllocation(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        brand = cls.env['fleet.vehicle.model.brand'].create({'name': 'TestBrand'})
        cls.fleet_model = cls.env['fleet.vehicle.model'].create(
            {'name': 'TestModel', 'brand_id': brand.id})
        cls.service_type = cls.env['fleet.service.type'].create(
            {'name': 'Test Service', 'category': 'service'})
        cls.today = date.today()
        cls.svc = cls.env['car_rental.availability']
        cls.Line = cls.env['car_rental.contract.vehicle.line']
        cls.Contract = cls.env['car_rental.contract']

    # ---------- helpers ----------
    def _day(self, n):
        return self.today + timedelta(days=n)

    def _car(self, plate):
        return self.env['fleet.vehicle'].create(
            {'model_id': self.fleet_model.id, 'license_plate': plate})

    def _contract(self, car=None, start=0, end=10):
        vals = {'start_date': self._day(start), 'end_date': self._day(end),
                'remaining_amount': 0}
        if car:
            vals['car_id'] = car.id
        return self.Contract.create(vals)

    def _line(self, contract, car, d_from, d_to, state='reserved'):
        return self.Line.create({
            'contract_id': contract.id, 'vehicle_id': car.id,
            'date_from': self._day(d_from), 'date_to': self._day(d_to),
            'state': state})

    def _service_log(self, car):
        return self.env['fleet.vehicle.log.services'].create(
            {'vehicle_id': car.id, 'service_type_id': self.service_type.id})

    # ---------- CR-19: availability ----------
    def test_draft_contract_does_not_block(self):
        car = self._car('TST001')
        self._contract(car=None)          # Draft بدون line = مش حجز
        self.assertTrue(self.svc._check_available(car, self._day(0), self._day(5)))

    def test_reserved_blocks_overlap(self):
        car = self._car('TST002')
        self._line(self._contract(), car, 5, 8, 'reserved')
        with self.assertRaises(ValidationError):
            self.svc._check_available(car, self._day(7), self._day(9))

    def test_active_blocks_overlap(self):
        car = self._car('TST003')
        self._line(self._contract(), car, 5, 8, 'active')
        with self.assertRaises(ValidationError):
            self.svc._check_available(car, self._day(6), self._day(7))

    def test_end_day_equal_start_day_is_conflict(self):
        car = self._car('TST004')
        self._line(self._contract(), car, 5, 8)
        with self.assertRaises(ValidationError):
            self.svc._check_available(car, self._day(8), self._day(10))
        with self.assertRaises(ValidationError):
            self.svc._check_available(car, self._day(3), self._day(5))
        self.assertTrue(self.svc._check_available(car, self._day(9), self._day(12)))
        self.assertTrue(self.svc._check_available(car, self._day(0), self._day(4)))

    def test_cancelled_and_released_do_not_block(self):
        car = self._car('TST005')
        line = self._line(self._contract(), car, 5, 8)
        line.write({'state': 'cancelled'})
        self.assertTrue(self.svc._check_available(car, self._day(5), self._day(8)))
        car2 = self._car('TST006')
        line2 = self._line(self._contract(), car2, 5, 8, 'active')
        line2.write({'state': 'released'})
        self.assertTrue(self.svc._check_available(car2, self._day(5), self._day(8)))

    def test_end_before_start_is_rejected(self):
        car = self._car('TST007')
        with self.assertRaises(ValidationError):
            self.svc._check_available(car, self._day(5), self._day(3))

    def test_exclude_own_line(self):
        car = self._car('TST008')
        line = self._line(self._contract(), car, 5, 8)
        self.assertTrue(self.svc._check_available(
            car, self._day(5), self._day(8), exclude_lines=line))

    def test_out_of_service_blocks(self):
        car = self._car('TST009')
        car.out_of_service = True
        with self.assertRaises(ValidationError):
            self.svc._check_available(car, self._day(0), self._day(2))
        car.out_of_service = False
        car.rental_state = 'out_of_service'
        with self.assertRaises(ValidationError):
            self.svc._check_available(car, self._day(0), self._day(2))

    def test_maintenance_in_progress_blocks_draft_does_not(self):
        car = self._car('TST010')
        log = self._service_log(car)
        self.assertEqual(log.state, 'new')
        self.assertTrue(self.svc._check_available(car, self._day(0), self._day(2)))
        log.state = 'running'
        with self.assertRaises(ValidationError):
            self.svc._check_available(car, self._day(0), self._day(2))
        log.state = 'done'
        self.assertTrue(self.svc._check_available(car, self._day(0), self._day(2)))

    def test_check_runs_in_backend_on_line_create(self):
        car = self._car('TST011')
        self._line(self._contract(), car, 5, 8)
        with self.assertRaises(ValidationError):
            self._line(self._contract(), car, 7, 9)      # بدون أي view
        car.out_of_service = True
        with self.assertRaises(ValidationError):
            self._line(self._contract(), car, 20, 22)

    def test_lock_vehicles_runs(self):
        car1, car2 = self._car('TST012'), self._car('TST013')
        self.svc._lock_vehicles(car1 | car2)
        self.svc._lock_vehicles(self.env['fleet.vehicle'])   # فاضي

    # ---------- CR-19: handover ----------
    def test_late_ongoing_blocks_handover_until_return(self):
        car = self._car('TST014')
        old = self._contract()
        self._line(old, car, -10, -3, 'active')        # متأخر وما رجعش
        new = self._contract(car=car, start=1, end=5)
        new._create_allocation_line()
        with self.assertRaises(UserError):
            new._activate_allocation()
        old._release_allocation()
        new._activate_allocation()
        line = new.vehicle_line_ids
        self.assertEqual(line.state, 'active')
        self.assertTrue(line.actual_handover_at)

    # ---------- CR-20: allocation history ----------
    def test_confirm_creates_first_allocation(self):
        car = self._car('TST015')
        contract = self._contract(car=car, start=1, end=4)
        self.assertFalse(contract.vehicle_line_ids)
        contract._create_allocation_line()
        contract._create_allocation_line()             # ما يكررش
        self.assertEqual(len(contract.vehicle_line_ids), 1)
        line = contract.vehicle_line_ids
        self.assertEqual(line.state, 'reserved')
        self.assertEqual(line.date_from, self._day(1))
        self.assertEqual(line.date_to, self._day(4))

    def test_confirm_fails_if_vehicle_already_booked(self):
        car = self._car('TST016')
        self._line(self._contract(), car, 1, 4)
        contract = self._contract(car=car, start=2, end=6)
        with self.assertRaises(ValidationError):
            contract._create_allocation_line()

    def test_return_and_cancel(self):
        car = self._car('TST017')
        contract = self._contract(car=car, start=0, end=3)
        contract._create_allocation_line()
        contract._activate_allocation()
        contract._release_allocation()
        line = contract.vehicle_line_ids
        self.assertEqual(line.state, 'released')
        self.assertTrue(line.actual_release_at)
        car2 = self._car('TST018')
        contract2 = self._contract(car=car2, start=0, end=3)
        contract2._create_allocation_line()
        contract2._cancel_allocation()
        self.assertEqual(contract2.vehicle_line_ids.state, 'cancelled')

    def test_one_active_line_per_contract(self):
        car1, car2 = self._car('TST019'), self._car('TST020')
        contract = self._contract()
        self._line(contract, car1, 0, 5, 'active')
        with self.assertRaises(IntegrityError), \
                mute_logger('odoo.sql_db'), self.cr.savepoint():
            self._line(contract, car2, 0, 5, 'active')

    def test_history_is_never_deleted(self):
        car = self._car('TST021')
        contract = self._contract()
        line = self._line(contract, car, 0, 3)
        with self.assertRaises(UserError):
            line.unlink()
        with self.assertRaises(IntegrityError), \
                mute_logger('odoo.sql_db'), self.cr.savepoint():
            contract.unlink()

    def test_closed_line_is_read_only(self):
        car = self._car('TST022')
        line = self._line(self._contract(), car, 0, 3, 'active')
        line.write({'state': 'released'})
        with self.assertRaises(UserError):
            line.write({'date_to': self._day(9)})

    def test_vehicle_history_lists_every_contract(self):
        car = self._car('TST023')
        self._line(self._contract(), car, 0, 3)
        self._line(self._contract(), car, 5, 8)
        self.assertEqual(len(car.rental_line_ids), 2)

    # ---------- CR-20: swap ----------
    def test_swap_closes_old_and_creates_new(self):
        car_a, car_b = self._car('TST024'), self._car('TST025')
        contract = self._contract(car=car_a, start=0, end=5)
        contract._create_allocation_line()
        contract._activate_allocation()
        contract.action_swap_vehicle(car_b)
        lines = contract.vehicle_line_ids
        self.assertEqual(len(lines), 2)                 # القديمة لسه موجودة
        old = lines.filtered(lambda l: l.vehicle_id == car_a)
        new = lines.filtered(lambda l: l.vehicle_id == car_b)
        self.assertEqual(old.state, 'released')
        self.assertTrue(old.actual_release_at)
        self.assertEqual(new.state, 'active')
        self.assertEqual(contract.car_id, car_b)

    def test_swap_to_booked_vehicle_is_rejected(self):
        car_a, car_b = self._car('TST026'), self._car('TST027')
        self._line(self._contract(), car_b, 0, 5)
        contract = self._contract(car=car_a, start=0, end=5)
        contract._create_allocation_line()
        contract._activate_allocation()
        with self.assertRaises(ValidationError):
            contract.action_swap_vehicle(car_b)

    def test_swap_requires_active_rental_and_different_car(self):
        car_a, car_b = self._car('TST028'), self._car('TST029')
        contract = self._contract(car=car_a, start=0, end=5)
        contract._create_allocation_line()              # reserved فقط
        with self.assertRaises(UserError):
            contract.action_swap_vehicle(car_b)
        contract._activate_allocation()
        with self.assertRaises(UserError):
            contract.action_swap_vehicle(car_a)

    def test_contract_actions_drive_allocation_lifecycle(self):
        car = self._car('TST030')
        contract = self._contract(car=car, start=0, end=5)
        contract.action_confirm()
        self.assertEqual(len(contract.vehicle_line_ids), 1)
        self.assertEqual(contract.vehicle_line_ids.state, 'reserved')
        self.assertTrue(contract.has_allocation_line)
        contract.action_start()
        self.assertEqual(contract.state, 'ongoing')
        self.assertEqual(contract.vehicle_line_ids.state, 'active')
        contract.action_return()
        self.assertEqual(contract.state, 'returned')
        self.assertEqual(contract.vehicle_line_ids.state, 'released')

    def test_swap_wizard_swaps_vehicle(self):
        car_a, car_b = self._car('TST031'), self._car('TST032')
        contract = self._contract(car=car_a, start=0, end=5)
        contract.action_confirm()
        contract.action_start()
        wiz = self.env['car_rental.swap.wizard'].create({
            'contract_id': contract.id,
            'new_vehicle_id': car_b.id,
            'swap_date': self._day(2),
        })
        wiz.action_swap()
        self.assertEqual(contract.car_id, car_b)
        self.assertEqual(len(contract.vehicle_line_ids), 2)
        self.assertEqual(
            contract.vehicle_line_ids.filtered(lambda l: l.vehicle_id == car_a).state,
            'released',
        )
        self.assertEqual(
            contract.vehicle_line_ids.filtered(lambda l: l.vehicle_id == car_b).state,
            'active',
        )