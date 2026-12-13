create view VW_Alex_QSM_Cost_vs_Budget as
SELECT
    vsl.VSL_NAME,
    bg.BG_AMNT,
    ord.UDEPTIN_NAME,
    ord.ORD_REF,
    inv.INV_REF,
    ord.ORD_DATE,
    ord.DATE_IN AS DLV_DT,
    inv.INV_DATE,
    ord.ORD_DESCR,
    inv.INV_DESCR,
    ord.CURR,
    inv.CRATE,
    ord.FL_DLT,
    ord.FL_APRV,
    ord.FL_STATUS,
    ord.UCS_REF,
    ord.ORD_NOTES,
    inv.CASES_REF,
    ordi.ITEM_VSL_ID,
    acc.BG_ACC_NAME AS Item_Account,
    inv.INV_CATEG,
    inv.SUPL_ID,
    i.ITM_DESCR,
    ordi.DLV_QNTY,
    ordi.ORD_PRC_NE,
    ordi.ORD_QNTY,
    ordi.ORD_PRC,
    supl.ADR_NAME,
    invi.INV_QNTY,
    invi.INV_PRC
FROM SLORD ord
LEFT JOIN SLORDI ordi ON ordi.SLORD_ID = ord.ID
LEFT JOIN VSL vsl ON vsl.ID = ordi.ITEM_VSL_ID
LEFT JOIN WHDOCI doci ON doci.SLORDI_ID = ordi.ID
LEFT JOIN SLINVI invi ON invi.SLORDI_ID = ordi.ID
LEFT JOIN SLINV inv ON inv.ID = invi.SLINV_ID
LEFT JOIN WHITEM i ON ordi.WHITEM_ID = i.ID
LEFT JOIN BGACC acc ON acc.ID = ordi.BGACC_ID
--LEFT JOIN BGACC_DPT ad ON ad.BGACC_ID = acc.ID AND ad.UDEPT_ID = 6 -- QSM
LEFT JOIN [SITE] st ON st.VSL_ID = ordi.ITEM_VSL_ID
LEFT JOIN BGTRAN bg ON bg.BGBCA_ID = acc.ID AND st.ID = bg.SITE_ID AND YEAR(ord.ORD_DATE) = YEAR(bg.BG_FRM)
LEFT JOIN ADRS supl ON supl.ID = ord.SUPL_ID

WHERE ord.FL_DLT = 0
AND ord.FL_APRV = 2
and acc.bg_acc_code in ('630000004','630000002','630000001','600000007')
AND year(ord.ORD_DATE) in (2025,2026)

UNION ALL ---------------------------------------------------------------

SELECT
    v.VSL_NAME,
    bg.BG_AMNT,
    NULL AS UDEPTIN_NAME,
    NULL AS ORD_REF,
    a.explan AS INV_REF,
    NULL AS ORD_DATE,
    NULL AS DLV_DT,
    d.TRNS_DATE AS INV_DATE,
    NULL AS ORD_DESCR,
    NULL AS INV_DESCR,
    NULL AS CURR,
    NULL AS CRATE,
    NULL AS FL_DLT,
    NULL AS FL_APRV,
    NULL AS FL_STATUS,
    NULL AS UCS_REF,
    NULL AS ORD_NOTES,
    NULL AS CASES_REF,
    NULL AS ITEM_VSL_ID,
    acc.BG_ACC_NAME AS Item_Account,
    NULL AS INV_CATEG,
    NULL AS SUPL_ID,
    NULL AS ITM_DESCR,
    NULL AS DLV_QNTY,
    NULL AS ORD_PRC_NE,
    NULL AS ORD_QNTY,
    NULL AS ORD_PRC,
    NULL AS ADR_NAME,
    1 AS INV_QNTY,
    a.AMNT_USD AS INV_PRC
FROM acanal a
JOIN ACDOC d ON d.id = a.acdoc_id
JOIN accard cd ON cd.id = a.ACC_ID
JOIN accmp c ON c.id = a.CMP_ID
JOIN ACINTGR intg ON intg.CMP_ID = c.id
JOIN [SITE] s ON s.ID = intg.VSL_ID
JOIN VSL v ON s.VSL_ID = v.ID

JOIN BGACC acc ON acc.BG_ACC_CODE = cd.CODE
JOIN BGTRAN bg ON bg.BGBCA_ID = acc.ID AND s.ID = bg.SITE_ID AND YEAR(d.TRNS_DATE) = YEAR(bg.BG_FRM)

WHERE cd.CODE = '600000007'
and year(d.TRNS_DATE) in (2025,2026)

