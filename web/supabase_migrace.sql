-- ============================================================
--  MIGRACE NA VÍCE LOTERIÍ (spusť v Supabase Dashboard → SQL Editor)
--  Přidá sloupec lottery_id do tabulek predikce, public_stats
--  a subscriptions a zpětně doplní 'maxa' stávajícím řádkům.
--
--  Bez této migrace web funguje ve zpětně kompatibilním režimu
--  (filtry se přeskočí), ale oddělení předplatných jednotlivých
--  loterií bude aktivní až po jejím spuštění.
-- ============================================================

-- 1) PRO data (čte je přihlášený uživatel s aktivním předplatným)
ALTER TABLE public.predikce      ADD COLUMN IF NOT EXISTS lottery_id text;
UPDATE public.predikce      SET lottery_id = 'maxa' WHERE lottery_id IS NULL;

-- 2) FREE data (čte je každý návštěvník)
ALTER TABLE public.public_stats  ADD COLUMN IF NOT EXISTS lottery_id text;
UPDATE public.public_stats  SET lottery_id = 'maxa' WHERE lottery_id IS NULL;

-- 3) Předplatná (oddělení podle loterie)
ALTER TABLE public.subscriptions ADD COLUMN IF NOT EXISTS lottery_id text;
UPDATE public.subscriptions SET lottery_id = 'maxa' WHERE lottery_id IS NULL;

-- 4) Indexy pro rychlé dotazy "poslední záznam dané loterie"
CREATE INDEX IF NOT EXISTS idx_predikce_loterie      ON public.predikce     (lottery_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_public_stats_loterie  ON public.public_stats (lottery_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_subscriptions_user    ON public.subscriptions (user_id, lottery_id);
