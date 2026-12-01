package dev.better.sheet.hotreload

internal class SignatureRules {
    fun label(): String = "Signature baseline"
}

internal class SignatureCaller {
    private val rules = SignatureRules()

    fun invoke(): String = rules.label()
}
