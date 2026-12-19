import unittest
from finora_studio import profile, clean, Options


class ImportTests(unittest.TestCase):
    def test_revenue_and_date(self):
        h=['Region','Item Type','Ship Date','Order Date','Order ID','Unit Price','Total Revenue']
        rows=[['Europe',str(i%3),'9/29/2011','9/12/2011' if i<508 else '9/29/2011',str(i),'47.45','949.00'] for i in range(1330)]
        opt=Options(**profile(h,rows)['options'])
        self.assertEqual((opt.metric,opt.when,opt.fmt,opt.group),(6,3,'month',1))
        good,_,q=clean(h,rows,opt)
        self.assertEqual((q['kept'],good[0][2]),(1330,'2011-09-12'))
        opt.fmt='day'
        self.assertEqual(clean(h,rows,opt)[2]['excluded'],822)

    def test_evidence(self):
        for dates,order in [(['13/4/2025','02/03/2025'],'day'),(['1/31/2026'],'month'),
                            (['31/1/2026','1/31/2026'],'mixed'),(['03/04/2025'],'ambiguous'),
                            (['2026-01-01','2024-02-29'],'neutral')]:
            field=profile(['date'],[[d] for d in dates])['fields'][0]
            self.assertEqual(field['dates']['order'],order)

    def test_id_and_price(self):
        self.assertEqual(profile(['Order ID','Unit Price'],[['123','55']])['options']['metric'],-1)
        self.assertEqual(profile(['meter_id','energy_kwh'],[['123','55']])['options']['metric'],1)
