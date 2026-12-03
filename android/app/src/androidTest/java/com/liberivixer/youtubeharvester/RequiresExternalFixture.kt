package com.liberivixer.youtubeharvester

/** Excluded only from fixture-free CI; opt-in device runs supply the inputs. */
@Retention(AnnotationRetention.RUNTIME)
@Target(AnnotationTarget.FUNCTION)
annotation class RequiresExternalFixture
